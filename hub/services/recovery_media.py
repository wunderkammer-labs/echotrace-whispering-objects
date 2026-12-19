import hashlib
import json
import os
import socket
import sqlite3
import ssl
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

from hub import identity_bundle
from hub.db.store import connect, mutation
from hub.local_control import read_packet, write_packet
from hub.recovery_key import AUTHORIZED_KEYS
from hub.services.assets import sync_directory
from hub.services.diagnostics import signal_issue
from hub.services.generation import Generations, write_text
from hub.services.time import Moment
from hub.services.visits import installation

FILESYSTEMS = frozenset({"vfat", "exfat"})
CERT_DIR = "echotrace"
RECOVERY_DIR = "echotrace-recovery"
BUNDLE = "installation.age"
CERTIFICATE = "echotrace-certificate.crt"
FINGERPRINT = "echotrace-fingerprint.txt"


def configured_socket() -> Path | None:
    value = os.environ.get("ECHOTRACE_MEDIA_SOCKET")
    return Path(value) if value else None


def passphrase_error(value: str) -> str:
    if not 10 <= len(value) <= 160 or any(ord(character) < 32 or character == "\x7f"
                                          for character in value):
        return "Enter a passphrase of 10 to 160 characters."
    return ""


def _empty(mount: Path, filesystem: str) -> None:
    if filesystem not in FILESYSTEMS:
        raise ValueError("Choose a FAT32 or exFAT USB stick.")
    if mount.is_symlink() or not mount.is_dir() or any(mount.iterdir()):
        raise ValueError("Choose an empty USB stick.")


def certificate_usb(mount: Path, filesystem: str, ca: Path) -> None:
    _empty(mount, filesystem)
    data = ca.read_text(encoding="ascii")
    der = ssl.PEM_cert_to_DER_cert(data)
    digests = (
        ("SHA-256", hashlib.sha256(der).hexdigest()),
        ("SHA-1", hashlib.sha1(der, usedforsecurity=False).hexdigest()),
    )
    fingerprints = "".join(
        f"{name}: {':'.join(digest[i:i + 2] for i in range(0, len(digest), 2)).upper()}\n"
        for name, digest in digests
    )
    with TemporaryDirectory(dir=mount, prefix=".echotrace-") as work:
        entry = Path(work) / CERT_DIR
        entry.mkdir()
        for name, content in ((CERTIFICATE, data), (FINGERPRINT, fingerprints)):
            with (entry / name).open("x", encoding="ascii") as stream:
                stream.write(content)
                stream.flush()
                os.fsync(stream.fileno())
        sync_directory(entry)
        entry.rename(mount / CERT_DIR)
        sync_directory(mount)


def _revision(db: sqlite3.Connection, root: Path) -> str:
    nodes = [tuple(row) for row in db.execute(
        "SELECT id,role,expected_release,credential_id,revoked FROM node ORDER BY id"
    )]
    transport = root / "transport"
    key = AUTHORIZED_KEYS.read_text().strip() if AUTHORIZED_KEYS.is_file() else ""
    current = transport / "current"
    revision = current.readlink().name if current.is_symlink() else ""
    payload = json.dumps([installation(db)["installation_id"], revision, key, nodes])
    return hashlib.sha256(payload.encode()).hexdigest()


def status(db: sqlite3.Connection, root: Path) -> str:
    try:
        previous = (root / "transport" / "recovery-stick").read_text().strip()
    except FileNotFoundError:
        return "missing"
    return "current" if previous == _revision(db, root) else "stale"


def sync_issues(db: sqlite3.Connection, root: Path, now: Moment) -> None:
    state = status(db, root)
    accounted = db.execute("SELECT 1 FROM staff_account").fetchone() is not None
    with mutation(db):
        signal_issue(
            db, "recovery/missing", "hub", "recovery_stick_missing", "check_today",
            accounted and state == "missing", now,
        )
        signal_issue(
            db, "recovery/stale", "hub", "recovery_stick_stale", "reminder",
            accounted and state == "stale", now,
        )


def recovery_usb(
    mount: Path, filesystem: str, root: Path, authorized_keys: Path, passphrase: str,
) -> None:
    if error := passphrase_error(passphrase):
        raise ValueError(error)
    folder = mount / RECOVERY_DIR
    if folder.is_dir() and not folder.is_symlink():
        if (
            filesystem not in FILESYSTEMS or set(mount.iterdir()) != {folder}
            or set(folder.iterdir()) != {folder / BUNDLE} or (folder / BUNDLE).is_symlink()
            or not (folder / BUNDLE).is_file()
        ):
            raise ValueError("Use a separate empty or existing recovery stick.")
    else:
        _empty(mount, filesystem)
    generations = Generations(root)
    identity = root / "identity"
    with generations.maintenance(shared=True), closing(
        connect(generations.path(generations.selected()) / "hub.db", readonly=True),
    ) as db:
        db.execute("BEGIN")
        revision = _revision(db, root)
        nodes = [
            identity_bundle.NodeRecord(
                row["id"], row["role"], row["release"], row["credential"], bool(row["revoked"]),
            )
            for row in db.execute(
                "SELECT id,role,expected_release AS release,credential_id AS credential,revoked"
                " FROM node"
            )
        ]
        with TemporaryDirectory(dir=mount, prefix=".echotrace-") as staged:
            staged_folder = Path(staged) / RECOVERY_DIR
            staged_folder.mkdir()
            identity_bundle.create(
                identity, nodes, [item.id for item in nodes if item.revoked],
                staged_folder / BUNDLE, passphrase, authorized_keys=authorized_keys,
            )
            if folder.is_dir():
                os.replace(staged_folder / BUNDLE, folder / BUNDLE)
                sync_directory(folder)
            else:
                staged_folder.rename(folder)
            sync_directory(mount)
    write_text(root / "transport" / "recovery-stick", revision + "\n", mode=0o644)


def request(action: str, *, passphrase: str = "") -> str:
    target = configured_socket()
    if target is None:
        return "The hub’s USB service is unavailable."
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as client:
            client.settimeout(30)
            client.connect(str(target))
            with client.makefile("rwb") as stream:
                write_packet(stream, {"action": action, "passphrase": passphrase})
                answer = read_packet(stream)
        error = answer.get("error")
        if answer.get("ok") is True:
            return ""
        return error if isinstance(error, str) else "The hub could not write the USB stick."
    except (OSError, ValueError):
        return "The hub could not write the USB stick. Try again."
