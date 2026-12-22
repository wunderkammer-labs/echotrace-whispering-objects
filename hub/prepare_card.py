import argparse
import json
import os
import re
import subprocess
from pathlib import Path
from typing import NoReturn

from hub.prepare_object import ROOT, prepare
from hub.services import object_join
from hub.services.recovery_media import FILESYSTEMS

CARD_MOUNT = Path("/mnt/object-card")
HOW_TO_TYPE = (
    "Type the command like this, using the hostname on the card’s label:\n"
    "  sudo /usr/lib/echotrace/launch prepare-card echotrace-object-1 whisper\n"
    "For the Mystery Object, type mystery instead of whisper.\n"
)
NO_CARD = (
    "The hub could not find the object card. Check that one card reader is plugged in"
    " with a freshly written object card in it, wait a few seconds and try again."
)
ALREADY_PREPARED = "This card is already prepared. Remove it and put in the next card."
NOT_OPENED = (
    "The hub could not open the card. Unplug the card reader, plug it back in,"
    " wait a few seconds and try again."
)
NOT_WRITTEN = (
    "The hub could not write to the card. Check that the card is pushed fully into the reader"
    " and try again."
)


IMAGER_NAMES = (
    ("firstrun.sh", re.compile(r"imager_custom\s+set_hostname\s+['\"]?([A-Za-z0-9-]+)")),
    ("user-data", re.compile(r"^hostname:\s*['\"]?([A-Za-z0-9-]+)", re.MULTILINE)),
    ("custom.toml", re.compile(r"^hostname\s*=\s*['\"]([A-Za-z0-9-]+)", re.MULTILINE)),
)


def card_hostname(mount: Path) -> str | None:
    for name, pattern in IMAGER_NAMES:
        try:
            text = (mount / name).read_text(errors="replace")
        except OSError:
            continue
        found = pattern.search(text)
        if found:
            return found.group(1)
    return None


def check_name(mount: Path, hostname: str) -> None:
    written = card_hostname(mount)
    if written is not None and written.lower() != hostname.lower():
        raise ValueError(
            f"This card is named {written}, but you typed {hostname}."
            " Check the name on the card’s label and type the command again."
        )


class _PlainParser(argparse.ArgumentParser):
    def error(self, message: str) -> NoReturn:
        self.exit(2, HOW_TO_TYPE)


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
        raise ValueError(NO_CARD)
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
        check_name(mount, hostname)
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


def plain_error(error: Exception) -> str:
    if isinstance(error, FileExistsError):
        return ALREADY_PREPARED
    if isinstance(error, subprocess.SubprocessError):
        return NOT_OPENED
    if isinstance(error, OSError):
        return NOT_WRITTEN
    return str(error)


def main() -> None:
    parser = _PlainParser(description="Prepare an object card on the hub.")
    parser.add_argument("hostname")
    parser.add_argument("role", choices=sorted(object_join.CARD_ROLES))
    args = parser.parse_args()
    if os.geteuid() != 0:
        parser.exit(1, "Start the command with sudo, then try again.\n" + HOW_TO_TYPE)
    try:
        files = prepare_on_card(args.hostname, args.role)
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        parser.exit(1, f"{plain_error(error)}\n")
    print(f"Card prepared for {args.hostname}.")
    print("Files written: " + ", ".join(files))
    print("Remove the card now.")


if __name__ == "__main__":
    main()
