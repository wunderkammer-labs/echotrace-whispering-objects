import argparse
import grp
import json
import os
import pwd
import shutil
import subprocess
from collections.abc import Callable
from contextlib import closing
from datetime import datetime, timezone
from getpass import getpass
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

from hub import identity_bundle
from hub.db.store import connect, open_current
from hub.nginx_settings import hub_config
from hub.object_authority import refresh
from hub.renewal import select_leaves
from hub.services.enrolment import enrol, revoke
from hub.services.generation import Generations, write_text
from hub.trust import Certificate, broker_settings, issuer, leaf

ROOT = Path("/var/lib/echotrace")
CONFIG = Path("/etc/echotrace")
RECOVERED = "replacement-roster.json"


def clear_fresh_identity(root: Path) -> None:
    store = Generations(root)
    with closing(connect(store.path(store.selected()) / "hub.db", readonly=True)) as db:
        if db.execute("SELECT 1 FROM staff_account LIMIT 1").fetchone() is not None:
            raise ValueError(
                "This hub already has an administrator account. "
                "Use Restore from a backup in System instead."
            )
    shutil.rmtree(root / "identity")
    shutil.rmtree(root / "transport", ignore_errors=True)


def prepare_identity(state: Path, recovery: Path | None, passphrase: str) -> dict[str, object]:
    identity = state / "identity"
    if identity.exists():
        if recovery is not None:
            raise ValueError("Replacement trust must be loaded before an identity is installed.")
        return {"nodes": json.loads((identity / RECOVERED).read_text())} if (
            identity / RECOVERED
        ).is_file() else {}
    with TemporaryDirectory(dir=state) as staged:
        directory = Path(staged)
        if recovery is not None:
            data = identity_bundle.load(recovery, directory, passphrase)
            write_text(
                directory / "identity" / RECOVERED, json.dumps(data.get("nodes", [])), mode=0o600,
            )
        else:
            generated = directory / "identity"
            generated.mkdir(mode=0o700)
            issuer(generated / "staff", "echotrace staff")
            issuer(generated / "broker", "echotrace objects")
            subprocess.run(
                ["ssh-keygen", "-q", "-t", "ed25519", "-N", "",
                 "-f", str(generated / "ssh_host_ed25519_key")],
                check=True, timeout=10,
            )
            data = {}
        (directory / "identity").rename(identity)
        return data


def _permissions(path: Path, group: str, mode: int) -> None:
    os.chown(path, 0, grp.getgrnam(group).gr_gid)
    path.chmod(mode)


def configure_hub(
    root: Path, configs: Path, recovered: dict[str, object],
) -> None:
    store = Generations(root)
    generation = store.path(store.selected())
    transport = root / "transport"
    transport.mkdir(exist_ok=True)
    identity = root / "identity"
    configs.mkdir(exist_ok=True)
    staff = Certificate(identity / "staff/issuer.pem", identity / "staff/issuer.key")
    broker = Certificate(identity / "broker/issuer.pem", identity / "broker/issuer.key")
    current = transport / "current"
    if not current.exists():
        directory = transport / str(uuid4())
        directory.mkdir(mode=0o755)
        staff_server = leaf(directory / "staff", "echotrace.local", staff, server=True)
        mqtt_server = leaf(directory / "broker", "echotrace.local", broker, server=True)
        staff_server.key.parent.chmod(0o755)
        _permissions(mqtt_server.key.parent, "mosquitto", 0o750)
        _permissions(mqtt_server.key, "mosquitto", 0o640)
        select_leaves(transport, directory)
    client = transport / "hub"
    if not client.exists():
        credentials = leaf(client, "hub", broker, server=False)
        _permissions(client, "echotrace-core", 0o750)
        _permissions(credentials.key, "echotrace-core", 0o640)
    for name, ca in (("staff-ca.pem", staff), ("broker-ca.pem", broker)):
        write_text(transport / name, ca.certificate.read_text(), mode=0o644)
    saved_key = identity / "recovery-authorized-keys"
    if saved_key.is_file():
        write_text(configs / saved_key.name, saved_key.read_text(), mode=0o644)
    ssh_host = identity / "ssh_host_ed25519_key"
    public_host = subprocess.run(
        ["ssh-keygen", "-y", "-f", str(ssh_host)], check=True, capture_output=True,
        text=True, timeout=5,
    ).stdout
    write_text(ssh_host.with_suffix(".pub"), public_host, mode=0o644)
    db_path = generation / "hub.db"
    with closing(connect(db_path)) as db:
        open_current(db)
        node_data = recovered.get("nodes", [])
        if not isinstance(node_data, list):
            raise ValueError("The recovery stick has invalid object records.")
        for node in node_data:
            if not db.execute("SELECT 1 FROM node WHERE id=?", (node["id"],)).fetchone():
                enrol(db, node["id"], node["role"], node["release"], node["credential"])
                if node["revoked"]:
                    revoke(db, node["id"])
        crl = transport / "node-revocations.pem"
        acl = transport / "broker.acl"
        refresh(db, root, broker, reload=lambda: None)
        db.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    _permissions(db_path, "echotrace-core", 0o660)
    assets = generation / "assets"
    assets.mkdir(exist_ok=True)
    _permissions(assets, "echotrace-core", 0o2770)
    _permissions(generation, "echotrace-core", 0o2770)
    _permissions(root, "echotrace-core", 0o2770)
    _permissions(store.directory, "echotrace-core", 0o2770)
    _permissions(store.pointer, "echotrace-core", 0o640)
    write_text(configs / "mosquitto.conf", broker_settings(
        "0.0.0.0", 8883, transport / "broker-ca.pem",
        Certificate(current / "broker/leaf.pem", current / "broker/leaf.key"), acl, crl,
    ), mode=0o644)
    write_text(configs / "nginx.conf", hub_config(root), mode=0o644)
    settings = {
        "state_root": str(root), "web_clock": True,
        "staff_tls": {"ca": str(transport / "staff-ca.pem"),
                      "certificate": str(current / "staff/leaf.pem")},
        "broker": {"host": "echotrace.local", "port": 8883,
                   "ca": str(transport / "broker-ca.pem"),
                   "certificate": str(client / "leaf.pem"), "key": str(client / "leaf.key")},
        "recovery_socket": "/run/echotrace-core/recovery.sock",
        "recovery_uid": pwd.getpwnam("echotrace-recovery").pw_uid,
    }
    write_text(configs / "hub.json", json.dumps(settings), mode=0o644)


WRONG_PASSPHRASE = "That passphrase didn’t open the recovery stick. Check it and try again."
GAVE_UP = (
    "Nothing was changed on this hub. Run the same command again when you have the passphrase."
)
LOADED = (
    "The recovery stick is loaded. This hub now carries the old hub’s identity, so staff"
    " devices and objects trust it without being set up again.\n"
    "Next, restart the hub with: sudo reboot"
)
REPLACEMENT = "replacement-hub"


def recovery_passphrase(
    recovery: Path, ask: Callable[[str], str] = getpass, tries: int = 3,
) -> str:
    try:
        recovery.stat()
    except OSError:
        raise SystemExit(
            f"Couldn’t find the recovery file at {recovery}. Check that the recovery stick is"
            " mounted and the path is typed exactly as in the guide."
        ) from None
    for _ in range(tries):
        passphrase = ask("Recovery stick passphrase: ")
        try:
            identity_bundle.read(recovery, passphrase)
        except (identity_bundle.BundleError, OSError):
            print(WRONG_PASSPHRASE)
            continue
        return passphrase
    raise SystemExit(GAVE_UP)


def load_replacement(root: Path, config: Path, recovery: Path, passphrase: str) -> None:
    if (root / "identity").exists():
        clear_fresh_identity(root)
    configure_hub(root, config, prepare_identity(root, recovery, passphrase))
    transport = root / "transport"
    write_text(transport / REPLACEMENT, "loaded from the recovery stick\n", mode=0o644)
    write_text(transport / "certificate-stick", "kept from the old hub\n", mode=0o644)
    write_text(transport / "first-boot-complete", _stamp(), mode=0o644)
    (root / "identity" / RECOVERED).unlink(missing_ok=True)


def _stamp() -> str:
    return datetime.now(timezone.utc).isoformat() + "\n"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--recovery", type=Path)
    args = parser.parse_args()
    if args.recovery is None:
        completed = ROOT / "transport/first-boot-complete"
        if completed.exists():
            return
        configure_hub(ROOT, CONFIG, prepare_identity(ROOT, None, ""))
        write_text(completed, _stamp(), mode=0o644)
        (ROOT / "identity" / RECOVERED).unlink(missing_ok=True)
        return
    passphrase = recovery_passphrase(args.recovery)
    try:
        load_replacement(ROOT, CONFIG, args.recovery, passphrase)
    except identity_bundle.BundleError:
        raise SystemExit(
            "The recovery file on this stick is damaged. Try another copy of the recovery"
            " stick, or contact your support provider."
        ) from None
    except ValueError as error:
        raise SystemExit(str(error)) from None
    print(LOADED)


if __name__ == "__main__":
    main()
