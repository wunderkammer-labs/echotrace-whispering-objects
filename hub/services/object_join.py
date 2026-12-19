import re
import sqlite3
import subprocess
from collections.abc import Callable
from hashlib import sha256
from secrets import token_urlsafe
from uuid import uuid4

from hub.db.store import mutation
from hub.services.activity import log_activity
from hub.services.enrolment import enrol
from hub.services.releases import VERSION
from shared.mqtt_topics import NODE_ID, RESERVED_IDS

CARD_ROLES = frozenset({"whisper", "mystery"})
MAX_CSR = 2_048
CODE = re.compile(r"[A-Za-z0-9_-]{43}")
CSR = re.compile(rb"-----BEGIN CERTIFICATE REQUEST-----\n[A-Za-z0-9+/=\n]+"
                 rb"-----END CERTIFICATE REQUEST-----\n?")


def prepare(db: sqlite3.Connection, hostname: str, role: str, release: str) -> str:
    if (
        not NODE_ID.fullmatch(hostname) or hostname in RESERVED_IDS or role not in CARD_ROLES
        or not VERSION.fullmatch(release)
    ):
        raise ValueError("The object card name, role or version is invalid.")
    code = token_urlsafe(32)
    with mutation(db):
        known = db.execute("SELECT revoked FROM node WHERE id=?", (hostname,)).fetchone()
        existing = db.execute(
            "SELECT 1 FROM object_join WHERE hostname=? AND state IN"
            " ('prepared','waiting','approved')",
            (hostname,),
        ).fetchone()
        if existing or (known and not known["revoked"]):
            raise ValueError("This object name is already in use.")
        db.execute(
            "INSERT INTO object_join(id,code_digest,hostname,role,release,state)"
            " VALUES (?,?,?,?,?,'prepared')",
            (str(uuid4()), sha256(code.encode("ascii")).hexdigest(), hostname, role, release),
        )
    return code


def verify(hostname: str, request: bytes) -> None:
    if len(request) > MAX_CSR or not CSR.fullmatch(request):
        raise ValueError("The object’s certificate request is invalid.")
    try:
        result = subprocess.run(
            ["openssl", "req", "-noout", "-verify", "-subject", "-nameopt", "RFC2253"],
            input=request, capture_output=True,
            timeout=3, check=False,
        )
    except subprocess.SubprocessError as error:
        raise ValueError("The object’s certificate request could not be verified.") from error
    lines = (result.stdout + b"\n" + result.stderr).strip().splitlines()
    subject = f"subject=CN={hostname}".encode("ascii")
    if (
        result.returncode
        or sorted(line.strip() for line in lines if line.strip()) not in (
            sorted((subject, b"verify OK")),
            sorted((subject, b"Certificate request self-signature verify OK")),
        )
    ):
        raise ValueError("The object’s certificate request is invalid.")


def submit(db: sqlite3.Connection, hostname: str, code: str, request: bytes) -> dict[str, str]:
    if not NODE_ID.fullmatch(hostname) or not CODE.fullmatch(code):
        raise ValueError("This object card could not be verified.")
    digest = sha256(code.encode("ascii")).hexdigest()
    row = db.execute(
        "SELECT request,state FROM object_join WHERE code_digest=? AND hostname=?",
        (digest, hostname),
    ).fetchone()
    if row is None or row["state"] == "denied":
        raise ValueError("This object card could not be verified.")
    if row["request"] is None:
        verify(hostname, request)
    with mutation(db):
        row = db.execute(
            "SELECT id,request,state,certificate FROM object_join"
            " WHERE code_digest=? AND hostname=?",
            (digest, hostname),
        ).fetchone()
        if row is None or row["state"] == "denied" or (
            row["request"] is not None and row["request"] != request
        ):
            raise ValueError("This object card could not be verified.")
        if row["state"] == "issued":
            enrolled = db.execute(
                "SELECT 1 FROM node WHERE id=? AND credential_id=? AND revoked=0",
                (hostname, row["id"]),
            ).fetchone()
            if enrolled is None:
                raise ValueError("This object card could not be verified.")
            return {"state": "issued", "certificate": row["certificate"]}
        if row["state"] == "prepared":
            db.execute(
                "UPDATE object_join SET state='waiting',request=? WHERE code_digest=?",
                (request, digest),
            )
    return {"state": "waiting"}


def waiting(db: sqlite3.Connection) -> list[sqlite3.Row]:
    return db.execute(
        "SELECT id,hostname FROM object_join WHERE state='waiting' ORDER BY hostname"
    ).fetchall()


def decide(db: sqlite3.Connection, identifier: str, approve: bool, actor: str, now: int) -> bool:
    with mutation(db):
        row = db.execute(
            "UPDATE object_join SET state=? WHERE id=? AND state='waiting' RETURNING hostname",
            ("approved" if approve else "denied", identifier),
        ).fetchone()
        if row is None:
            return False
        kind = "object_join_approved" if approve else "object_join_denied"
        log_activity(db, now, kind, {"hostname": row["hostname"]}, actor)
        return True


def issue_next(
    db: sqlite3.Connection,
    sign: Callable[[str, str, bytes], str],
    publish: Callable[[sqlite3.Connection], None],
) -> bool:
    with mutation(db):
        waiting = db.execute(
            "SELECT id,hostname,role,release,request FROM object_join WHERE state='approved'"
            " ORDER BY hostname LIMIT 1"
        ).fetchone()
        if waiting is None:
            return False
        identifier, hostname = waiting["id"], waiting["hostname"]
        certificate = sign(hostname, identifier, waiting["request"])
        enrol(db, hostname, waiting["role"], waiting["release"], identifier, reauthorised=True)
        publish(db)
        db.execute(
            "UPDATE object_join SET state='issued',certificate=? WHERE id=?",
            (certificate, identifier),
        )
        return True
