import argparse
import json
import os
import stat
import subprocess
import zipfile
from collections.abc import Iterable
from pathlib import Path
from tempfile import NamedTemporaryFile, TemporaryDirectory
from typing import IO

from hub.services import archives, offline_runtime, versions
from hub.services.assets import sha256_file, sync_directory

MANIFEST = "release.json"
SIGNATURE = "release.sig"
REPOSITORY = "https://github.com/wunderkammer-labs/echotrace-whispering-objects"
TRUST_ROOT = Path("/etc/echotrace/release-trust")
VERSION = versions.RELEASE
REQUIRED = frozenset({"hub/", "node/"})
REQUIRED_DOCS = "docs/visitor_and_reports.md"
MAX_ENTRIES = 16_384
MAX_BYTES = 4 * 1024**3


class NotAnUpdate(archives.ArchiveError):
    pass


class Untrusted(archives.ArchiveError):
    pass


class NotNewer(archives.ArchiveError):
    def __init__(self, version: str, same: bool) -> None:
        super().__init__("The release is not newer than the installed version.")
        self.version = version
        self.same = same


def _version(raw: object) -> tuple[int, ...]:
    if not isinstance(raw, str):
        raise archives.ArchiveError("The release version is invalid.")
    try:
        return versions.key(raw)
    except ValueError as error:
        raise archives.ArchiveError("The release version is invalid.") from error


def _canonical(manifest: dict[str, object]) -> bytes:
    return json.dumps(manifest, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def _openssl(args: Iterable[str]) -> subprocess.CompletedProcess[str]:
    try:
        return subprocess.run(
            ("openssl", *args), capture_output=True, check=False, text=True, timeout=5,
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        raise archives.ArchiveError("The release signature tool is unavailable.") from error


def _curve(key: Path, *, public: bool) -> bool:
    command = ["pkey", "-in", str(key), "-text_pub", "-noout"]
    if public:
        command.append("-pubin")
    else:
        command.extend(("-passin", "pass:"))
    result = _openssl(command)
    return result.returncode == 0 and "ASN1 OID: prime256v1" in result.stdout.splitlines()


def _trusted_keys(trust: Path, owner: int) -> list[Path]:
    def protected(path: Path, kind: int) -> bool:
        attributes = path.lstat()
        return (
            stat.S_IFMT(attributes.st_mode) == kind and attributes.st_uid == owner
            and not attributes.st_mode & 0o022
        )

    try:
        if not protected(trust, stat.S_IFDIR):
            raise archives.ArchiveError("The trusted release key directory is not protected.")
        return [key for key in sorted(trust.glob("*.pem")) if protected(key, stat.S_IFREG)]
    except OSError as error:
        raise archives.ArchiveError("The trusted release keys are unavailable.") from error


def _signature(data: bytes, signature: bytes, trust: Path, owner: int) -> None:
    with TemporaryDirectory() as directory:
        manifest, signed = Path(directory) / MANIFEST, Path(directory) / SIGNATURE
        manifest.write_bytes(data)
        signed.write_bytes(signature)
        for key in _trusted_keys(trust, owner):
            if _curve(key, public=True) and _openssl(
                ("dgst", "-sha256", "-verify", str(key), "-signature", str(signed), str(manifest))
            ).returncode == 0:
                return
    raise Untrusted("The release signature is not trusted.")


def configured_repository() -> str:
    return REPOSITORY if os.environ.get("ECHOTRACE_RELEASE_REPOSITORY") == REPOSITORY else ""


def _roles(names: Iterable[str]) -> None:
    roots = {name.partition("/")[0] + "/" for name in names if "/" in name}
    if not REQUIRED <= roots or not roots <= REQUIRED | {"docs/"}:
        raise archives.ArchiveError("The release must include hub and node software.")
    for name in names:
        if name.startswith("docs/") and name != REQUIRED_DOCS:
            raise archives.ArchiveError("The release contains an unexpected document.")
    if REQUIRED_DOCS not in names:
        raise archives.ArchiveError("The release is missing its documentation.")


def verify(
    source: IO[bytes], destination: Path, *, current: str, trust: Path | None = None,
    trusted_owner: int = 0,
) -> str:
    trust = TRUST_ROOT if trust is None else trust
    with zipfile.ZipFile(source) as archive:
        members = archives.entries(archive, max_entries=MAX_ENTRIES, max_bytes=MAX_BYTES)
        signed = members.get(SIGNATURE)
        if MANIFEST not in members or signed is None or signed.file_size > 128:
            raise NotAnUpdate("The release is missing a manifest or signature.")
        manifest = archives.read_manifest(archive, members[MANIFEST])
        canonical = _canonical(manifest)
        if archive.read(members[MANIFEST]) != canonical:
            raise archives.ArchiveError("The signed release manifest is not canonical.")
        _signature(canonical, archive.read(signed), trust, trusted_owner)
        if manifest.get("format") != 1:
            raise archives.ArchiveError("The release format is unsupported.")
        version = manifest.get("version")
        if _version(version) <= _version(current):
            raise NotNewer(str(version), _version(version) == _version(current))
        hashes = archives.file_hashes(manifest.get("files"), members,
                                      frozenset({MANIFEST, SIGNATURE}))
        _roles(hashes)
        archives.extract(archive, members, hashes, destination)
        return str(version)


def _host_files(host: Path, role: str) -> None:
    from hub.services.host_files import TARGETS

    if not all((host / name).is_file() for name in TARGETS[role]):
        raise archives.ArchiveError("The release is missing its setup files.")


def build(version: str, source: Path, signing_key: Path, output: Path) -> None:
    _version(version)
    if not configured_repository():
        raise archives.ArchiveError("The release repository address is not configured.")
    if signing_key.resolve().is_relative_to(source.resolve()):
        raise archives.ArchiveError("Keep the signing key outside the release inputs.")
    if not _curve(signing_key, public=False):
        raise archives.ArchiveError("The release requires an ECDSA P-256 signing key.")
    if not (source / REQUIRED_DOCS).is_file():
        raise archives.ArchiveError("The release is missing its documentation.")
    for role in ("hub", "node"):
        offline_runtime.preflight(source / role, role, version)
        _host_files(source / role / "host", role)
    files = {}
    for path in sorted(source.rglob("*")):
        if path.is_symlink() or not (path.is_file() or path.is_dir()):
            raise archives.ArchiveError("Release inputs must be regular files and directories.")
        if path.is_file():
            files[path.relative_to(source).as_posix()] = path
    _roles(files)
    size = sum(path.stat().st_size for path in files.values())
    if len(files) + 2 > MAX_ENTRIES or size > MAX_BYTES:
        raise archives.ArchiveError("The release exceeds its file limits.")
    hashes = {name: sha256_file(path) for name, path in files.items()}
    canonical = _canonical({"format": 1, "version": version, "files": hashes})
    if len(canonical) > archives.MAX_MANIFEST_BYTES:
        raise archives.ArchiveError("The release manifest is too large.")
    with TemporaryDirectory() as directory:
        manifest, signed = Path(directory) / MANIFEST, Path(directory) / SIGNATURE
        manifest.write_bytes(canonical)
        signature = _openssl(
            ("dgst", "-sha256", "-sign", str(signing_key), "-passin", "pass:",
             "-out", str(signed), str(manifest))
        )
        if signature.returncode:
            raise archives.ArchiveError("The release could not be signed.")
        _pack(output, files, canonical, signed.read_bytes())


def _pack(output: Path, files: dict[str, Path], manifest: bytes, signature: bytes) -> None:
    with NamedTemporaryFile(dir=output.parent, delete=False) as handle:
        temporary = Path(handle.name)
    try:
        with zipfile.ZipFile(temporary, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            archive.writestr(MANIFEST, manifest)
            archive.writestr(SIGNATURE, signature)
            for name, path in files.items():
                archive.write(path, name)
        with temporary.open("rb") as stream:
            os.fsync(stream.fileno())
        os.replace(temporary, output)
        sync_directory(output.parent)
    finally:
        temporary.unlink(missing_ok=True)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--version", required=True)
    parser.add_argument("--inputs", type=Path, required=True)
    parser.add_argument("--key", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--deployment", type=Path)
    args = parser.parse_args()
    try:
        if args.deployment is not None:
            from hub.services.host_files import stage

            stage(args.deployment, args.inputs)
        build(args.version, args.inputs, args.key, args.output)
    except (archives.ArchiveError, OSError) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
