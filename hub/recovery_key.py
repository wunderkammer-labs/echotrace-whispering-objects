import argparse
import os
from pathlib import Path
from tempfile import NamedTemporaryFile

from hub.services.assets import sync_directory
from shared.recovery_keys import public_key

AUTHORIZED_KEYS = Path("/etc/echotrace/recovery-authorized-keys")


def install(source: Path, destination: Path) -> None:
    key = public_key(source)
    with NamedTemporaryFile(dir=destination.parent, mode="w", encoding="ascii",
                            delete=False) as stream:
        temporary = Path(stream.name)
        try:
            os.fchmod(stream.fileno(), 0o644)
            stream.write(f"restrict {key}\n")
            stream.flush()
            os.fsync(stream.fileno())
            os.replace(temporary, destination)
            sync_directory(destination.parent)
        finally:
            temporary.unlink(missing_ok=True)


def main() -> None:
    parser = argparse.ArgumentParser(description="Replace the hub’s public recovery key locally.")
    parser.add_argument("public_key", type=Path)
    args = parser.parse_args()
    if os.geteuid() != 0:
        parser.error("Run at the hub as a local administrator.")
    try:
        install(args.public_key, AUTHORIZED_KEYS)
    except (OSError, ValueError) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
