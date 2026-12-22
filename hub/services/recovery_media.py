import hashlib
import json
import os
import shutil
import socket
import sqlite3
import ssl
import subprocess
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

from hub import identity_bundle, recovery_key
from hub.db.store import connect, mutation
from hub.local_control import read_packet, write_packet
from hub.recovery_key import AUTHORIZED_KEYS
from hub.services.assets import sync_directory
from hub.services.diagnostics import signal_issue
from hub.services.generation import Generations, write_text
from hub.services.time import Moment
from hub.services.visits import installation
from shared.recovery_keys import public_key

FILESYSTEMS = frozenset({"vfat", "exfat"})
CERT_DIR = "echotrace"
RECOVERY_DIR = "echotrace-recovery"
BUNDLE = "installation.age"
CERTIFICATE = "echotrace-certificate.crt"
FINGERPRINT = "echotrace-fingerprint.txt"
RECOVERY_KEY = "recovery-key"
HUB_KEY = "hub-key.pub"
TOOLS = (
    ("fix-hub-clock-mac.command", "Fix the hub clock (Mac).command"),
    ("fix-hub-clock-windows.cmd", "Fix the hub clock (Windows).cmd"),
    ("fix-hub-clock.ps1", "fix-hub-clock.ps1"),
)
STICK_FILES = frozenset({BUNDLE, RECOVERY_KEY, HUB_KEY, *(name for _, name in TOOLS)})
COMPUTER_LEFTOVERS = frozenset({
    ".DS_Store", ".Spotlight-V100", ".TemporaryItems", ".Trashes", ".fseventsd",
    ".metadata_never_index", "$RECYCLE.BIN", "System Volume Information",
})


def configured_socket() -> Path | None:
    value = os.environ.get("ECHOTRACE_MEDIA_SOCKET")
    return Path(value) if value else None


def passphrase_error(value: str) -> str:
    if not 10 <= len(value) <= 160 or any(ord(character) < 32 or character == "\x7f"
                                          for character in value):
        return "Enter a passphrase of 10 to 160 characters."
    return ""


def _contents(folder: Path) -> set[Path]:
    return {
        entry for entry in folder.iterdir()
        if entry.name not in COMPUTER_LEFTOVERS and not entry.name.startswith("._")
    }


def _empty(mount: Path, filesystem: str) -> None:
    if filesystem not in FILESYSTEMS:
        raise ValueError("Choose a FAT32 or exFAT USB stick.")
    if mount.is_symlink() or not mount.is_dir() or _contents(mount):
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


def _installed_key(keys: Path) -> str:
    return keys.read_text().strip() if keys.is_file() else ""


def _revision(db: sqlite3.Connection, root: Path, key: str) -> str:
    nodes = [tuple(row) for row in db.execute(
        "SELECT id,role,credential_id,revoked FROM node ORDER BY id"
    )]
    transport = root / "transport"
    current = transport / "current"
    revision = current.readlink().name if current.is_symlink() else ""
    payload = json.dumps([installation(db)["installation_id"], revision, key, nodes])
    return hashlib.sha256(payload.encode()).hexdigest()


def status(db: sqlite3.Connection, root: Path, keys: Path = AUTHORIZED_KEYS) -> str:
    try:
        previous = (root / "transport" / "recovery-stick").read_text().strip()
    except FileNotFoundError:
        return "missing"
    return "current" if previous == _revision(db, root, _installed_key(keys)) else "stale"


def sync_issues(
    db: sqlite3.Connection, root: Path, now: Moment, keys: Path = AUTHORIZED_KEYS,
) -> None:
    state = status(db, root, keys)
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


def _new_key_pair(work: Path, passphrase: str) -> tuple[Path, Path]:
    private = work / RECOVERY_KEY
    subprocess.run(
        ["ssh-keygen", "-q", "-t", "ed25519", "-C", "echotrace recovery", "-f", str(private)],
        input=f"{passphrase}\n{passphrase}\n".encode(), capture_output=True, check=True,
        timeout=30, start_new_session=True,
    )
    entry = work / "authorized-keys"
    entry.write_text(f"restrict {public_key(private.with_suffix('.pub'))}\n", encoding="ascii")
    return private, entry


def _copy(source: Path, target: Path) -> None:
    with source.open("rb") as reader, target.open("xb") as writer:
        shutil.copyfileobj(reader, writer)
        writer.flush()
        os.fsync(writer.fileno())


def _stage_tools(folder: Path) -> None:
    tools = Path(__file__).resolve().parent.parent / "data" / "recovery"
    for packaged, name in TOOLS:
        _copy(tools / packaged, folder / name)


def _existing_stick(mount: Path, filesystem: str, folder: Path) -> bool:
    if not folder.is_dir() or folder.is_symlink():
        _empty(mount, filesystem)
        return False
    names = {entry.name for entry in _contents(folder)}
    if (
        filesystem not in FILESYSTEMS or _contents(mount) != {folder}
        or not names <= STICK_FILES or (folder / BUNDLE).is_symlink()
        or not (folder / BUNDLE).is_file()
        or any((folder / name).is_symlink() for name in names)
    ):
        raise ValueError("Use a separate empty or existing recovery stick.")
    return True


def recovery_usb(
    mount: Path, filesystem: str, root: Path, authorized_keys: Path, passphrase: str,
) -> None:
    if error := passphrase_error(passphrase):
        raise ValueError(error)
    folder = mount / RECOVERY_DIR
    existing = _existing_stick(mount, filesystem, folder)
    generations = Generations(root)
    identity = root / "identity"
    host_key = identity / "ssh_host_ed25519_key.pub"
    pin = public_key(host_key)
    with generations.maintenance(shared=True), closing(
        connect(generations.path(generations.selected()) / "hub.db", readonly=True),
    ) as db, TemporaryDirectory(prefix="echotrace-recovery-key-") as keys:
        private, entry = _new_key_pair(Path(keys), passphrase)
        db.execute("BEGIN")
        revision = _revision(db, root, entry.read_text().strip())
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
                staged_folder / BUNDLE, passphrase, authorized_keys=entry,
            )
            _copy(private, staged_folder / RECOVERY_KEY)
            with (staged_folder / HUB_KEY).open("x", encoding="ascii") as stream:
                stream.write(f"{pin}\n")
                stream.flush()
                os.fsync(stream.fileno())
            _stage_tools(staged_folder)
            sync_directory(staged_folder)
            if existing:
                retired = Path(staged) / "retired"
                folder.rename(retired)
            staged_folder.rename(folder)
            sync_directory(mount)
        recovery_key.install(private.with_suffix(".pub"), authorized_keys)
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
