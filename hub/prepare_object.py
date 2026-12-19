import argparse
import os
import shutil
from contextlib import closing
from pathlib import Path

from hub import __version__
from hub.db.store import connect, mutation
from hub.services import object_join
from hub.services.assets import sync_directory
from hub.services.generation import Generations, write_text

ROOT = Path("/var/lib/echotrace")


def prepare(root: Path, card: Path, hostname: str, role: str) -> None:
    if not card.is_dir() or card.is_symlink():
        raise ValueError("Choose the mounted object card.")
    certificate = (root / "identity" / "staff" / "issuer.pem").read_text(encoding="ascii")
    if not certificate.startswith("-----BEGIN CERTIFICATE-----\n"):
        raise ValueError("The hub’s public certificate is unavailable.")
    generations = Generations(root)
    with generations.maintenance(shared=True), closing(
        connect(generations.path(generations.selected()) / "hub.db"),
    ) as db:
        folder = card / "echotrace-object"
        folder.mkdir(mode=0o700)
        try:
            with mutation(db):
                code = object_join.prepare(db, hostname, role, __version__)
                write_text(folder / "hub.crt", certificate, mode=0o644)
                write_text(folder / "join-code", code + "\n", mode=0o600)
                write_text(folder / "role", role + "\n", mode=0o644)
                sync_directory(card)
        except BaseException:
            shutil.rmtree(folder)
            raise


def main() -> None:
    parser = argparse.ArgumentParser(description="Prepare a named object card on the hub.")
    parser.add_argument("card", type=Path)
    parser.add_argument("hostname")
    parser.add_argument("role", choices=sorted(object_join.CARD_ROLES))
    args = parser.parse_args()
    if os.geteuid() != 0:
        parser.error("Run at the hub as a local administrator.")
    try:
        prepare(ROOT, args.card, args.hostname, args.role)
    except (OSError, ValueError) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
