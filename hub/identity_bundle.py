import fcntl
import json
import os
import pty
import select
import shutil
import subprocess
import termios
from collections.abc import Sequence
from dataclasses import dataclass
from hashlib import sha256
from io import BytesIO
from pathlib import Path, PurePosixPath
from secrets import token_hex
from tarfile import TarFile, TarInfo
from tempfile import TemporaryDirectory
from threading import Thread
from time import time

from hub.services.assets import sync_directory

FORMAT = 1
ROOT = "identity"
REQUIRED = (
    "staff/issuer.pem",
    "staff/issuer.key",
    "broker/issuer.pem",
    "broker/issuer.key",
    "ssh_host_ed25519_key",
)
MAX_ENTRIES = 64
MAX_BYTES = 8 * 1024 * 1024
PASSPHRASE_CONFIRMATIONS = 2


class BundleError(ValueError):
    pass


@dataclass(frozen=True)
class NodeRecord:
    id: str
    role: str
    release: str
    credential: str
    revoked: bool


PROMPT_WAIT_SECONDS = 20


def _take_terminal() -> None:
    fcntl.ioctl(0, termios.TIOCSCTTY, 0)


def _answer_prompts(
    process: subprocess.Popen[bytes], master: int, passphrase: str, confirmations: int
) -> None:
    deadline = time() + PROMPT_WAIT_SECONDS
    answered = 0
    seen = b""
    while process.poll() is None and time() < deadline:
        ready, _, _ = select.select([master], [], [], 0.2)
        if not ready:
            continue
        try:
            seen += os.read(master, 1024)
        except OSError:
            return
        if answered < confirmations and seen.rstrip().endswith(b":"):
            os.write(master, (passphrase + "\n").encode())
            answered += 1
            seen = b""


def age(args: Sequence[str], passphrase: str, confirmations: int) -> bytes:
    if not passphrase or "\n" in passphrase:
        raise BundleError("Invalid passphrase")
    master, slave = pty.openpty()
    try:
        process = subprocess.Popen(
            ("age", *args),
            stdin=slave,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            start_new_session=True,
            preexec_fn=_take_terminal,
        )
        terminal = Thread(
            target=_answer_prompts, args=(process, master, passphrase, confirmations)
        )
        terminal.start()
        try:
            output, error = process.communicate(timeout=PROMPT_WAIT_SECONDS)
        except subprocess.TimeoutExpired as exc:
            process.kill()
            process.communicate()
            raise BundleError("The recovery bundle took too long to prepare.") from exc
        finally:
            terminal.join()
    finally:
        os.close(master)
        os.close(slave)
    if process.returncode != 0:
        message = error.decode(errors="replace").strip()
        raise BundleError(message or "age refused the operation")
    return output


def encrypt(plain: bytes, passphrase: str) -> bytes:
    with TemporaryDirectory() as scratch:
        source = Path(scratch) / "bundle.tar"
        target = Path(scratch) / "bundle.age"
        source.write_bytes(plain)
        age(("-p", "-o", str(target), str(source)), passphrase, PASSPHRASE_CONFIRMATIONS)
        return target.read_bytes()


def decrypt(encrypted: bytes, passphrase: str) -> bytes:
    with TemporaryDirectory() as scratch:
        source = Path(scratch) / "bundle.age"
        source.write_bytes(encrypted)
        return age(("-d", str(source)), passphrase, 1)


def manifest(
    files: dict[str, bytes],
    nodes: Sequence[NodeRecord],
    revoked: Sequence[str],
    created_ms: int,
) -> dict[str, object]:
    if len(files) > MAX_ENTRIES or sum(map(len, files.values())) > MAX_BYTES:
        raise BundleError("Trust material is too large for one bundle")
    if any(PurePosixPath(name).is_absolute() for name in files):
        raise BundleError("Invalid trust path")
    hashes = {name: sha256(data).hexdigest() for name, data in sorted(files.items())}
    present = {PurePosixPath(name).relative_to(ROOT).as_posix() for name in hashes}
    missing = [name for name in REQUIRED if name not in present]
    if missing:
        raise BundleError(f"Trust material is incomplete: {', '.join(missing)}")
    return {
        "format": FORMAT,
        "created_ms": created_ms,
        "nodes": [
            {
                "id": node.id,
                "role": node.role,
                "release": node.release,
                "credential": node.credential,
                "revoked": node.revoked,
            }
            for node in sorted(nodes, key=lambda node: node.id)
        ],
        "revocations": sorted(revoked),
        "enrolment": {
            "host_key_sha256": sha256(files[f"{ROOT}/ssh_host_ed25519_key"]).hexdigest(),
            "authorised_keys_sha256": (
                sha256(files[f"{ROOT}/recovery-authorized-keys"]).hexdigest()
                if f"{ROOT}/recovery-authorized-keys" in files
                else None
            ),
        },
        "files": hashes,
    }


def archive(files: dict[str, bytes], manifest: dict[str, object]) -> bytes:
    with BytesIO() as buffer:
        with TarFile.open(fileobj=buffer, mode="w") as tar:
            entries = {"manifest.json": json.dumps(manifest, sort_keys=True).encode()}
            entries.update(files)
            for name, data in entries.items():
                info = TarInfo(name)
                info.size = len(data)
                info.mtime = 0
                info.mode = 0o600
                info.uid = info.gid = 0
                info.uname = info.gname = ""
                tar.addfile(info, BytesIO(data))
        return buffer.getvalue()


def create(
    identity: Path,
    nodes: Sequence[NodeRecord],
    revoked: Sequence[str],
    output: Path,
    passphrase: str,
    created_ms: int | None = None,
    *,
    authorized_keys: Path | None = None,
) -> dict[str, object]:
    files: dict[str, bytes] = {}
    for path in sorted(identity.rglob("*")):
        if path.is_symlink():
            raise BundleError("Trust material must not contain links")
        if path.is_file():
            files[f"{ROOT}/{path.relative_to(identity).as_posix()}"] = path.read_bytes()
    if authorized_keys is not None and authorized_keys.is_file():
        files[f"{ROOT}/recovery-authorized-keys"] = authorized_keys.read_bytes()
    moment = int(time() * 1000) if created_ms is None else created_ms
    sealed = manifest(files, nodes, revoked, moment)
    encrypted = encrypt(archive(files, sealed), passphrase)
    temporary = output.with_name(f".{output.name}.{token_hex(8)}")
    try:
        temporary.write_bytes(encrypted)
        temporary.chmod(0o600)
        with temporary.open("rb") as handle:
            os.fsync(handle.fileno())
        os.replace(temporary, output)
    finally:
        temporary.unlink(missing_ok=True)
    sync_directory(output.parent)
    return sealed


def read(path: Path, passphrase: str) -> tuple[dict[str, object], dict[str, bytes]]:
    encrypted = path.read_bytes()
    if len(encrypted) > MAX_BYTES:
        raise BundleError("Bundle is too large")
    plain = decrypt(encrypted, passphrase)
    if len(plain) > MAX_BYTES:
        raise BundleError("Bundle is too large")
    files: dict[str, bytes] = {}
    with TarFile.open(fileobj=BytesIO(plain), mode="r:") as tar:
        members = tar.getmembers()
        if len(members) > MAX_ENTRIES + 1 or any(not member.isfile() for member in members):
            raise BundleError("Bundle holds unexpected entries")
        selected = {member.name: member for member in members}
        if len(selected) != len(members) or "manifest.json" not in selected:
            raise BundleError("Bundle has no manifest")
        handle = tar.extractfile(selected["manifest.json"])
        if handle is None:
            raise BundleError("Bundle manifest is unreadable")
        sealed: dict[str, object] = json.loads(handle.read())
        if sealed.get("format") != FORMAT:
            raise BundleError("Unsupported bundle format")
        raw = sealed.get("files")
        if not isinstance(raw, dict) or set(raw) != set(selected) - {"manifest.json"}:
            raise BundleError("Bundle manifest does not match its entries")
        hashes = {str(name): str(digest) for name, digest in raw.items()}
        for name, member in selected.items():
            if name == "manifest.json":
                continue
            if not name.startswith(f"{ROOT}/") or ".." in PurePosixPath(name).parts:
                raise BundleError("Invalid trust path")
            handle = tar.extractfile(member)
            if handle is None:
                raise BundleError("Bundle entry is unreadable")
            files[name] = handle.read()
            if sha256(files[name]).hexdigest() != hashes[name]:
                raise BundleError("Bundle entry failed verification")
    present = {PurePosixPath(name).relative_to(ROOT).as_posix() for name in files}
    missing = [name for name in REQUIRED if name not in present]
    if missing:
        raise BundleError(f"Trust material is incomplete: {', '.join(missing)}")
    return sealed, files


def load(path: Path, destination: Path, passphrase: str) -> dict[str, object]:
    sealed, files = read(path, passphrase)
    if destination.exists() and any(destination.iterdir()):
        raise BundleError("The destination is not empty")
    root = destination / ROOT
    root.mkdir(parents=True, mode=0o700, exist_ok=True)
    try:
        for name, data in sorted(files.items()):
            target = destination / PurePosixPath(name)
            target.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
            target.write_bytes(data)
            target.chmod(0o600)
            with target.open("rb") as handle:
                os.fsync(handle.fileno())
        sync_directory(destination)
    except OSError as error:
        shutil.rmtree(destination, ignore_errors=True)
        raise BundleError(str(error)) from error
    return sealed
