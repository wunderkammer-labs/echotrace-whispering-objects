import argparse
import json
import os
import subprocess
from pathlib import Path

from hub.prepare_object import ROOT, prepare
from hub.services import object_join
from hub.services.recovery_media import FILESYSTEMS

CARD_MOUNT = Path("/mnt/object-card")


def _mounts(device: dict[str, object]) -> list[Path]:
    raw = device.get("mountpoints")
    if not isinstance(raw, list):
        single = device.get("mountpoint")
        raw = [single] if single else []
    return [Path(str(item)) for item in raw if item]


def find_card() -> tuple[Path, str, Path | None]:
    scanned = subprocess.run(
        ["lsblk", "--paths", "--json", "--output", "NAME,TYPE,TRAN,LABEL,FSTYPE,MOUNTPOINTS"],
        capture_output=True, text=True, timeout=3, check=True,
    )
    tree = json.loads(scanned.stdout)
    candidates: list[tuple[Path, str, Path | None]] = []
    for disk in tree["blockdevices"]:
        if disk.get("type") != "disk" or disk.get("tran") != "usb":
            continue
        for device in disk.get("children", [disk]):
            path = Path(str(device.get("name", "")))
            filesystem = str(device.get("fstype") or "")
            if device.get("label") != "bootfs" or filesystem not in FILESYSTEMS:
                continue
            mounts = _mounts(device)
            candidates.append((path, filesystem, mounts[0] if mounts else None))
    if len(candidates) != 1:
        raise ValueError("Plug in one object card reader with a bootfs card and try again.")
    return candidates[0]


def prepare_on_card(hostname: str, role: str) -> list[str]:
    device, filesystem, existing = find_card()
    mount = existing
    if mount is None:
        CARD_MOUNT.mkdir(mode=0o700, parents=True, exist_ok=True)
        subprocess.run(
            ["mount", "-t", filesystem, "-o", "rw,nodev,nosuid,noexec,umask=077",
             str(device), str(CARD_MOUNT)],
            capture_output=True, timeout=5, check=True,
        )
        mount = CARD_MOUNT
    try:
        prepare(ROOT, mount, hostname, role)
        folder = mount / "echotrace-object"
        files = sorted(item.name for item in folder.iterdir()) if folder.is_dir() else []
        if not {"hub.crt", "join-code", "role"} <= set(files):
            raise ValueError("The card did not contain the prepared object files.")
        subprocess.run(["sync"], capture_output=True, timeout=5, check=True)
    finally:
        if existing is None:
            subprocess.run(["umount", str(mount)], capture_output=True, timeout=5, check=True)
    if existing is not None:
        subprocess.run(["umount", str(existing)], capture_output=True, timeout=5, check=True)
    return files


def main() -> None:
    parser = argparse.ArgumentParser(description="Prepare an object card on the hub.")
    parser.add_argument("hostname")
    parser.add_argument("role", choices=sorted(object_join.CARD_ROLES))
    args = parser.parse_args()
    if os.geteuid() != 0:
        parser.error("Run at the hub as a local administrator.")
    try:
        files = prepare_on_card(args.hostname, args.role)
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        parser.exit(1, f"{error}\n")
    print(f"Card prepared for {args.hostname}.")
    print("Files written: " + ", ".join(files))
    print("Remove the card now.")


if __name__ == "__main__":
    main()
