import argparse
import json
import pwd
import signal
import stat
import subprocess
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from threading import Event

from hub.identity_bundle import BundleError
from hub.local_control import ControlSocket
from hub.recovery_key import AUTHORIZED_KEYS
from hub.services import recovery_media
from hub.services.generation import write_text

ROOT = Path("/var/lib/echotrace")
MOUNT = Path("/run/echotrace-media/stick")


def removable() -> list[tuple[Path, str]]:
    scanned = subprocess.run(
        ["lsblk", "--paths", "--json", "--output", "NAME,TYPE,TRAN,FSTYPE,MOUNTPOINTS"],
        capture_output=True, timeout=3, check=True,
    )
    tree = json.loads(scanned.stdout)
    candidates = []
    for disk in tree["blockdevices"]:
        if disk["type"] != "disk" or disk["tran"] != "usb":
            continue
        for device in disk.get("children", [disk]):
            path = Path(device["name"])
            filesystem = device.get("fstype")
            mounts = device.get("mountpoints")
            if mounts is None:
                mountpoint = device.get("mountpoint")
                mounts = [mountpoint] if mountpoint else []
            if filesystem not in recovery_media.FILESYSTEMS or any(mounts or []):
                continue
            if path.parent == Path("/dev") and stat.S_ISBLK(path.lstat().st_mode):
                candidates.append((path, filesystem))
    return candidates


@contextmanager
def stick() -> Iterator[tuple[Path, str]]:
    devices = removable()
    if len(devices) != 1:
        raise ValueError("Plug in one available FAT32 or exFAT USB stick.")
    source, filesystem = devices[0]
    MOUNT.mkdir(mode=0o700, exist_ok=True)
    subprocess.run(
        ["mount", "-t", filesystem, "-o", "rw,nodev,nosuid,noexec,umask=077",
         str(source), str(MOUNT)], capture_output=True, timeout=5, check=True,
    )
    try:
        yield MOUNT, filesystem
    finally:
        subprocess.run(["umount", str(MOUNT)], capture_output=True, timeout=5, check=True)


def certificate() -> None:
    marker = ROOT / "transport" / "certificate-stick"
    if marker.exists():
        return
    with stick() as (mount, filesystem):
        recovery_media.certificate_usb(mount, filesystem, ROOT / "identity" / "staff/issuer.pem")
    write_text(marker, "ready\n", mode=0o644)


def handle(request: dict[str, object]) -> dict[str, object]:
    action = request.get("action")
    passphrase = request.get("passphrase")
    if set(request) != {"action", "passphrase"} or not isinstance(passphrase, str):
        return {"error": "The USB request could not be read."}
    try:
        if action == "certificate" and not passphrase:
            certificate()
        elif action == "recovery":
            if error := recovery_media.passphrase_error(passphrase):
                return {"error": error}
            with stick() as (mount, filesystem):
                recovery_media.recovery_usb(mount, filesystem, ROOT, AUTHORIZED_KEYS, passphrase)
        else:
            return {"error": "That USB action is unavailable."}
    except (OSError, subprocess.SubprocessError):
        return {"error": "The hub could not write the USB stick. Try another stick."}
    except BundleError:
        return {"error": "The hub could not protect the recovery bundle. Try again."}
    except ValueError as error:
        return {"error": str(error)}
    return {"ok": True}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--socket", type=Path, required=True)
    args = parser.parse_args()
    listener = ControlSocket(
        args.socket, group="echotrace-proxy", peer_uid=pwd.getpwnam("echotrace-web").pw_uid,
    )
    stop = Event()
    for name in (signal.SIGINT, signal.SIGTERM):
        signal.signal(name, lambda _signum, _frame: stop.set())
    ticks = 0
    try:
        while not stop.wait(0.1):
            listener.poll(handle)
            if ticks % 50 == 0 and not (ROOT / "transport" / "certificate-stick").exists():
                handle({"action": "certificate", "passphrase": ""})
            ticks += 1
    finally:
        listener.close()


if __name__ == "__main__":
    main()
