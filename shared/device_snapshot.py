import os
import platform
import shutil
import subprocess
import sys
import sysconfig
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from pathlib import Path

from shared.incidents import wall_ms

COMMAND_SECONDS = 20


@dataclass(frozen=True)
class Section:
    name: str
    collected_ms: int
    content: str


COMMANDS: dict[str, tuple[tuple[str, ...], ...]] = {
    "system": (
        ("uname", "-a"), ("uptime",), ("hostnamectl",), ("timedatectl",), ("who", "-b"),
        ("last", "-x", "-n", "50"),
    ),
    "services": (
        ("systemctl", "--no-pager", "--failed"),
        ("systemctl", "--no-pager", "list-units", "--all"),
        ("systemctl", "--no-pager", "list-timers", "--all"),
        ("systemctl", "--no-pager", "--lines=0", "--full", "status", "echotrace*", "nginx*",
         "bluetooth*"),
    ),
    "processes": (("ps", "-ww", "-eo", "pid,ppid,user,stat,pcpu,pmem,rss,lstart,args"),),
    "storage-and-memory": (
        ("df", "-h"), ("df", "-i"), ("free", "-m"), ("lsblk",), ("mount",),
        ("journalctl", "--disk-usage"),
    ),
    "temperature-and-power": (
        ("vcgencmd", "measure_temp"), ("vcgencmd", "get_throttled"), ("vcgencmd", "measure_volts"),
    ),
    "network": (
        ("ip", "address"), ("ip", "route"), ("ip", "-s", "link"), ("ip", "neighbour"),
        ("ss", "-tulpn"), ("nmcli", "--fields", "all", "device", "show"),
        ("nmcli", "device", "wifi", "list", "--rescan", "no"), ("iw", "dev"),
        ("iw", "dev", "wlan0", "link"), ("iw", "reg", "get"),
    ),
    "bluetooth-and-peripherals": (
        ("bluetoothctl", "show"), ("rfkill",), ("lsusb",), ("aplay", "-l"), ("lsmod",),
        ("i2cdetect", "-l"),
    ),
    "packages": (("dpkg-query", "--show", "--showformat=${Package} ${Version} ${Status}\\n"),),
}
FILES: dict[str, tuple[str, ...]] = {
    "system": (
        "/etc/os-release", "/etc/hostname", "/proc/device-tree/model", "/proc/cmdline",
        "/proc/cpuinfo", "/etc/echotrace/host-version", "/boot/firmware/config.txt",
    ),
    "storage-and-memory": ("/proc/meminfo", "/proc/pressure/memory", "/proc/pressure/io"),
    "temperature-and-power": ("/sys/class/thermal/thermal_zone0/temp",),
    "network": ("/etc/hosts", "/etc/resolv.conf", "/proc/net/wireless"),
}


def run(arguments: tuple[str, ...]) -> str:
    title = "$ " + " ".join(arguments)
    if shutil.which(arguments[0]) is None:
        return f"{title}\n[not available on this device]\n"
    try:
        result = subprocess.run(
            arguments, stdin=subprocess.DEVNULL, capture_output=True, check=False,
            timeout=COMMAND_SECONDS, env={**os.environ, "LC_ALL": "C.UTF-8", "COLUMNS": "240"},
        )
    except (OSError, subprocess.SubprocessError) as error:
        return f"{title}\n[could not run: {error}]\n"
    output = (result.stdout + result.stderr).decode("utf-8", "replace").rstrip()
    ending = f"\n[ended with code {result.returncode}]" if result.returncode else ""
    return f"{title}\n{output}{ending}\n"


def show(path: str) -> str:
    try:
        content = Path(path).read_bytes().decode("utf-8", "replace").rstrip("\0\n")
    except OSError as error:
        content = f"[not available on this device: {error.strerror}]"
    return f"# {path}\n{content}\n"


def python_packages() -> str:
    names = sorted({
        folder.name.removesuffix(".dist-info").replace("-", "==", 1)
        for folder in Path(sysconfig.get_path("purelib")).glob("*.dist-info")
    }, key=str.lower)
    head = f"# Python {sys.version.split()[0]} on {platform.platform()}\n"
    return head + "\n".join(names) + "\n"


def written(name: str, write: Callable[[], str]) -> Section:
    try:
        content = write()
    except (OSError, ValueError, RuntimeError) as error:
        content = f"[could not be collected: {type(error).__name__}: {error}]\n"
    return Section(name, wall_ms(), content)


def collect(more: Iterable[tuple[str, Callable[[], str]]] = ()) -> list[Section]:
    sections = []
    for name, commands in COMMANDS.items():
        parts = [*(show(path) for path in FILES.get(name, ())), *map(run, commands)]
        if name == "packages":
            parts.append(python_packages())
        sections.append(Section(name, wall_ms(), "\n".join(parts)))
    return sections + [written(name, write) for name, write in more]
