import os
import sqlite3
from collections.abc import Callable
from contextlib import closing
from pathlib import Path
from subprocess import SubprocessError
from tempfile import TemporaryDirectory
from uuid import UUID

from hub.db.store import connect
from hub.renewal import reload_transport
from hub.services import object_join
from hub.services.assets import sync_directory
from hub.services.generation import Generations, write_text
from hub.services.visits import installation
from hub.trust import Certificate, broker_acl, openssl, revocation_list
from shared.mqtt_topics import NODE_ID

CLIENT_PROFILE = (
    "basicConstraints=critical,CA:FALSE\n"
    "keyUsage=critical,digitalSignature\n"
    "extendedKeyUsage=clientAuth\n"
)


def sign(
    root: Path, authority: Certificate, hostname: str, identifier: str, csr: bytes,
) -> str:
    serial = UUID(identifier)
    if not NODE_ID.fullmatch(hostname):
        raise ValueError("Invalid object hostname")
    root.mkdir(mode=0o700, exist_ok=True)
    output = root / f"{hostname}.{serial}.pem"
    if not output.exists():
        object_join.verify(hostname, csr)
        with TemporaryDirectory(dir=root) as scratch:
            work = Path(scratch)
            request, profile, candidate = work / "request", work / "profile", work / "client.pem"
            request.write_bytes(csr)
            profile.write_text(CLIENT_PROFILE)
            openssl(
                "x509", "-req", "-sha256", "-in", str(request),
                "-CA", str(authority.certificate), "-CAkey", str(authority.key),
                "-set_serial", f"0x{serial.hex}", "-days", "365", "-extfile", str(profile),
                "-out", str(candidate),
            )
            with candidate.open("rb") as handle:
                os.fsync(handle.fileno())
            candidate.replace(output)
            sync_directory(root)
    return output.read_text(encoding="ascii")


def refresh(
    db: sqlite3.Connection, root: Path, authority: Certificate,
    *, reload: Callable[[], None] | None = None,
) -> None:
    reload = reload_transport if reload is None else reload
    rows = db.execute("SELECT id,role,credential_id FROM node WHERE revoked=0").fetchall()
    active = {row["id"]: row["credential_id"] for row in rows}
    roles = {row["id"]: row["role"] for row in rows}
    certificates = root / "identity" / "node-certificates"
    retired = [
        (parts[0], path) for path in certificates.glob("*.pem")
        if len(parts := path.stem.split(".")) == 2 and active.get(parts[0]) != parts[1]
    ]
    transport = root / "transport"
    acl = transport / "broker.acl"
    write_text(acl, broker_acl(roles), mode=0o644)
    revocation_list(authority, retired, transport / "node-revocations.pem")
    reload()


def refresh_permissions(root: Path, *, reload: Callable[[], None] | None = None) -> bool:
    generations = Generations(root)
    with generations.maintenance(shared=True):
        db_path = generations.path(generations.selected()) / "hub.db"
        with closing(connect(db_path, readonly=True)) as db:
            roles = {
                row["id"]: row["role"]
                for row in db.execute("SELECT id,role FROM node WHERE revoked=0")
            }
            acl = root / "transport" / "broker.acl"
            before = acl.read_text()
            if before == broker_acl(roles):
                return False
            broker = root / "identity" / "broker"
            try:
                refresh(
                    db, root, Certificate(broker / "issuer.pem", broker / "issuer.key"),
                    reload=reload,
                )
            except (OSError, ValueError, SubprocessError):
                write_text(acl, before, mode=0o644)
                raise
    return True


def approve_next(root: Path) -> bool:
    generations = Generations(root)
    with generations.maintenance(shared=True):
        db_path = generations.path(generations.selected()) / "hub.db"
        with closing(connect(db_path)) as db:
            if not installation(db)["clock_confirmed"] or not db.execute(
                "SELECT 1 FROM object_join WHERE state='approved'"
            ).fetchone():
                return False
            identity = root / "identity"
            authority = Certificate(identity / "broker" / "issuer.pem",
                                    identity / "broker" / "issuer.key")
            return object_join.issue_next(
                db,
                lambda name, identifier, csr: sign(
                    identity / "node-certificates", authority, name, identifier, csr,
                ),
                lambda enrolled: refresh(enrolled, root, authority),
            )
