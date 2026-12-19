import json
import os
import platform
import re
import shutil
import subprocess
import zipfile
from pathlib import Path

from hub.services import versions
from hub.services.archives import ArchiveError
from hub.services.assets import sha256_file, sync_directory

REQUIREMENT = re.compile(
    r"(?P<name>[A-Za-z0-9_.-]+)==(?P<version>[A-Za-z0-9.+_-]+)"
    r"(?P<hashes>(?: --hash=sha256:[0-9a-f]{64})+)"
)
HASH = re.compile(r"--hash=sha256:([0-9a-f]{64})")
WHEEL = re.compile(
    r"(?P<name>[^-]+)-(?P<version>[^-]+)(?:-[^-]+)?-"
    r"(?P<python>[^-]+)-(?P<abi>[^-]+)-(?P<platform>[^-]+)\.whl"
)
MACHINE_ALIASES = {
    "arm64": ("arm64", "aarch64"),
    "aarch64": ("aarch64", "arm64"),
    "amd64": ("x86_64", "amd64"),
    "x86_64": ("x86_64", "amd64"),
}
TOOLS = {
    "hub": ("openssl", "ssh-keygen", "age", "nginx", "mosquitto", "lsblk", "mount", "umount"),
    "node": ("openssl",),
}
REQUIRED_APP_FILES = (
    "hub/data/language_catalogue.json",
    "hub/data/report_fonts/NotoSans.ttf",
)


def _normal(name: str) -> str:
    return re.sub(r"[-_.]+", "_", name).lower()


def _requirements(source: Path) -> dict[str, tuple[str, set[str]]]:
    try:
        lines = (source / "requirements.txt").read_text().splitlines()
    except (OSError, ValueError) as error:
        raise ArchiveError("The offline runtime instructions are missing or unreadable.") from error
    if not lines or any(not REQUIREMENT.fullmatch(line) for line in lines):
        raise ArchiveError("The offline package list must pin echotrace and every dependency.")
    parsed: dict[str, tuple[str, set[str]]] = {}
    for line in lines:
        match = REQUIREMENT.fullmatch(line)
        if match is None:
            raise ArchiveError("The offline package list is invalid.")
        hashes = set(HASH.findall(match.group("hashes")))
        if not hashes:
            raise ArchiveError("The offline package list must pin every package hash.")
        name = _normal(match.group("name"))
        if name in parsed:
            raise ArchiveError("The offline package list contains a duplicate package.")
        parsed[name] = (match.group("version"), hashes)
    return parsed


def _wheel_platform_ok(platform_tag: str) -> bool:
    machine = platform.machine().lower()
    aliases = MACHINE_ALIASES.get(machine, (machine,))
    system = platform.system()
    for tag in platform_tag.lower().split("."):
        if tag == "any":
            return True
        if system == "Linux" and tag.startswith(("linux_", "manylinux")) and any(
            tag.endswith(f"_{alias}") for alias in aliases
        ):
            return True
        if system == "Darwin" and tag.startswith("macosx_") and (
            tag.endswith("_universal2") or any(tag.endswith(f"_{alias}") for alias in aliases)
        ):
            return True
    return False


def _check_wheels(
    source: Path, requirements: dict[str, tuple[str, set[str]]], accepted: frozenset[str],
) -> Path:
    wheels = source / "wheels"
    if not wheels.is_dir():
        raise ArchiveError("The release is missing its offline packages.")
    found: dict[str, Path] = {}
    for path in sorted(wheels.glob("*.whl")):
        match = WHEEL.fullmatch(path.name)
        if match is None or not _wheel_platform_ok(match.group("platform")):
            continue
        name = _normal(match.group("name"))
        expected = requirements.get(name)
        if expected is None:
            continue
        accepted_versions = accepted if name == "echotrace" else {expected[0]}
        if match.group("version") not in accepted_versions:
            continue
        digest = sha256_file(path)
        if digest in expected[1]:
            found[name] = path
    missing = sorted(set(requirements) - set(found))
    if missing:
        raise ArchiveError("The release is missing a verified offline package.")
    return found[_normal("echotrace")]


def _check_package_data(wheel: Path) -> None:
    try:
        with zipfile.ZipFile(wheel) as archive:
            names = set(archive.namelist())
    except (OSError, zipfile.BadZipFile) as error:
        raise ArchiveError("The offline package could not be read.") from error
    if not set(REQUIRED_APP_FILES) <= names:
        raise ArchiveError("The release is missing language or font data.")


def _check_system(source: Path) -> None:
    packages = source / "system"
    if not packages.is_dir() or not any(packages.glob("*.deb")):
        raise ArchiveError("The release is missing its offline system packages.")


def _accepted(version: str) -> frozenset[str]:
    try:
        return frozenset({version, versions.normalised(version)})
    except ValueError:
        return frozenset({version})


def preflight(source: Path, role: str, version: str) -> None:
    accepted = _accepted(version)
    try:
        info = json.loads((source / "runtime.json").read_text())
    except (OSError, ValueError) as error:
        raise ArchiveError("The offline runtime instructions are missing or unreadable.") from error
    if not isinstance(info, dict) or (
        info.get("role"), info.get("system"), info.get("machine"),
    ) != (role, platform.system(), platform.machine()) or info.get("version") not in accepted:
        raise ArchiveError("This release is for a different device or platform.")
    requirements = _requirements(source)
    if (
        _normal("echotrace") not in requirements
        or requirements[_normal("echotrace")][0] not in accepted
    ):
        raise ArchiveError("The offline package list must pin echotrace and every dependency.")
    wheel = _check_wheels(source, requirements, accepted)
    _check_package_data(wheel)
    _check_system(source)


def _run(command: list[str], *, timeout: int) -> None:
    environment = {
        **os.environ, "PIP_CONFIG_FILE": os.devnull,
        "PIP_DISABLE_PIP_VERSION_CHECK": "1", "PYTHONNOUSERSITE": "1",
    }
    try:
        subprocess.run(
            command, check=True, stdin=subprocess.DEVNULL, capture_output=True,
            env=environment, timeout=timeout,
        )
    except (OSError, subprocess.SubprocessError) as error:
        raise ArchiveError("The candidate software could not be prepared or checked.") from error


def prepare(source: Path, destination: Path, role: str, version: str) -> Path:
    preflight(source, role, version)
    if any(shutil.which(tool) is None for tool in TOOLS[role]):
        raise ArchiveError("The installed image is missing a required system tool.")
    system_python = Path("/usr/bin/python3")
    _run([str(system_python), "-Im", "venv", "--copies", str(destination)], timeout=90)
    python = destination / "bin" / "python"
    _run([
        str(python), "-Im", "pip", "--isolated", "install", "--no-index", "--no-deps",
        "--require-hashes", "--only-binary=:all:", "--find-links", str(source / "wheels"),
        "-r", str(source / "requirements.txt"),
    ], timeout=180)
    _run([str(python), "-Im", "pip", "--isolated", "check"], timeout=15)
    for directory, _, files in os.walk(destination, topdown=False):
        for item in files:
            candidate = Path(directory) / item
            if not candidate.is_symlink():
                with candidate.open("rb") as handle:
                    os.fsync(handle.fileno())
        sync_directory(Path(directory))
    return python


def run_candidate(python: Path, role: str, version: str, candidate: Path, mode: str) -> None:
    _run([
        str(python), "-Im", f"{'hub' if role == 'hub' else 'nodes'}.release_health",
        mode, version, str(candidate),
    ], timeout=120)
