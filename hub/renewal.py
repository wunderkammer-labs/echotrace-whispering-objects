import grp
import os
import subprocess
from collections.abc import Callable
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from hub.services.assets import sync_directory
from hub.services.time import DAY_MS
from hub.trust import Certificate, leaf


def select_leaves(root: Path, candidate: Path) -> None:
    pointer = root / f".leaves-{uuid4()}"
    pointer.symlink_to(candidate.name, target_is_directory=True)
    try:
        os.replace(pointer, root / "current")
        sync_directory(root)
    finally:
        pointer.unlink(missing_ok=True)


def rotate_leaves(
    root: Path,
    staff_ca: Certificate,
    broker_ca: Certificate,
    reload: Callable[[], None],
    broker_group: str | None = None,
) -> None:
    current = root / "current"
    old = current.resolve(strict=True)
    if old.parent != root.resolve() or not current.is_symlink():
        raise ValueError("Unexpected installation certificate layout")
    candidate = root / str(uuid4())
    candidate.mkdir(mode=0o755)
    staff = leaf(candidate / "staff", "echotrace.local", staff_ca, server=True)
    staff.key.parent.chmod(0o755)
    broker = leaf(candidate / "broker", "echotrace.local", broker_ca, server=True)
    if broker_group is not None:
        gid = grp.getgrnam(broker_group).gr_gid
        for path in (broker.key, broker.certificate, broker.key.parent):
            os.chown(path, -1, gid)
        broker.key.parent.chmod(0o750)
        broker.key.chmod(0o640)
    sync_directory(candidate)
    select_leaves(root, candidate)
    try:
        reload()
    except (OSError, ValueError, subprocess.SubprocessError):
        select_leaves(root, old)
        reload()
        raise


def reload_transport() -> None:
    subprocess.run(
        ["systemctl", "reload", "nginx.service", "echotrace-broker.service"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
        check=True,
        timeout=4,
    )


RENEW_DAYS = 60


def expiry_ms(certificate: Path) -> int:
    result = subprocess.run(
        ["openssl", "x509", "-enddate", "-noout", "-in", str(certificate)],
        capture_output=True,
        text=True,
        check=True,
        timeout=5,
    )
    stamp = result.stdout.strip().removeprefix("notAfter=")
    moment = datetime.strptime(stamp, "%b %d %H:%M:%S %Y %Z").replace(tzinfo=timezone.utc)
    return int(moment.timestamp() * 1000)


def leaves(root: Path) -> tuple[Path, Path]:
    current = root / "current"
    return current / "staff" / "leaf.pem", current / "broker" / "leaf.pem"


def renewal_due(root: Path, wall_ms: int) -> bool:
    return min(expiry_ms(path) for path in leaves(root)) - wall_ms <= RENEW_DAYS * DAY_MS


def renew_if_due(
    root: Path,
    staff_ca: Certificate,
    broker_ca: Certificate,
    reload: Callable[[], None],
    wall_ms: int,
    clock_confirmed: bool,
    broker_group: str | None = None,
) -> bool:
    if not clock_confirmed or not renewal_due(root, wall_ms):
        return False
    rotate_leaves(root, staff_ca, broker_ca, reload, broker_group)
    return True
