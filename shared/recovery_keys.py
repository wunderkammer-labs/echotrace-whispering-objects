import base64
import binascii
from pathlib import Path

ALGORITHM = "ssh-ed25519"
ED25519_PREFIX = b"\x00\x00\x00\x0bssh-ed25519\x00\x00\x00\x20"


def public_key(path: Path) -> str:
    with path.open("rb") as handle:
        raw = handle.read(1025)
    try:
        items = raw.decode("ascii").strip().splitlines()
        if len(raw) > 1024 or len(items) != 1:
            raise ValueError
        algorithm, encoded, *_ = items[0].split()
        key = base64.b64decode(encoded, validate=True)
        if (
            algorithm != ALGORITHM or not key.startswith(ED25519_PREFIX)
            or len(key) != len(ED25519_PREFIX) + 32
        ):
            raise ValueError
    except (ValueError, UnicodeError, binascii.Error) as error:
        raise ValueError("Choose a single OpenSSH Ed25519 public key.") from error
    return f"{ALGORITHM} {base64.b64encode(key).decode('ascii')}"
