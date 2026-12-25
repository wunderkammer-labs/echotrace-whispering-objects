import http.client
import json
import os
import ssl
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event

from shared.incidents import record
from shared.mqtt_topics import NODE_ID, named
from shared.mqtt_transport import BrokerCredentials

HUB = "echotrace.local"
JOIN = "/node/v1/join"


def certificate_request(hostname: str, key: Path) -> bytes:
    if not NODE_ID.fullmatch(hostname):
        raise ValueError("Invalid object hostname.")
    key.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with TemporaryDirectory(dir=key.parent) as scratch:
        generated = Path(scratch) / "object.key"
        if not key.exists():
            subprocess.run(
                ["openssl", "genpkey", "-algorithm", "EC", "-pkeyopt",
                 "ec_paramgen_curve:prime256v1", "-out", str(generated)],
                check=True, timeout=5, capture_output=True,
            )
            generated.chmod(0o600)
            with generated.open("rb") as handle:
                os.fsync(handle.fileno())
            generated.replace(key)
        stable = key.with_name("object-join.csr")
        if not stable.is_file():
            request = subprocess.run(
                ["openssl", "req", "-new", "-sha256", "-subj", f"/CN={hostname}",
                 "-key", str(key)], check=True, timeout=5, capture_output=True,
            ).stdout
            install(stable, request)
        return stable.read_bytes()


def install(path: Path, data: bytes) -> None:
    with TemporaryDirectory(dir=path.parent) as scratch:
        candidate = Path(scratch) / "staged"
        with candidate.open("xb") as handle:
            os.fchmod(handle.fileno(), 0o600)
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        candidate.replace(path)
        descriptor = os.open(path.parent, os.O_RDONLY)
        try:
            os.fsync(descriptor)
        finally:
            os.close(descriptor)


def request_join(
    context: ssl.SSLContext, hostname: str, code: str, request: bytes,
) -> dict[str, str] | None:
    connection = http.client.HTTPSConnection(HUB, context=context, timeout=5)
    try:
        payload = {"hostname": hostname, "code": code, "request": request.decode("ascii")}
        connection.request("POST", JOIN, json.dumps(payload), {"Content-Type": "application/json"})
        reply = connection.getresponse()
        if reply.status == 403:
            raise ValueError("This object card was refused. Check its name and prepare it again.")
        if reply.status != 200:
            return None
        data = reply.read(8193)
        if len(data) > 8192:
            raise ValueError("The hub’s reply is too large.")
        result = json.loads(data)
        if not isinstance(result, dict) or not all(isinstance(v, str) for v in result.values()):
            raise ValueError("The hub sent an invalid object credential.")
        return dict(result)
    finally:
        connection.close()


def accept(broker: BrokerCredentials, result: dict[str, str]) -> None:
    ca = result["broker_ca"].encode("ascii")
    cert = result["certificate"].encode("ascii")
    with TemporaryDirectory() as work:
        trust, leaf = Path(work) / "ca", Path(work) / "leaf"
        trust.write_bytes(ca)
        leaf.write_bytes(cert)
        subprocess.run(
            ["openssl", "verify", "-purpose", "sslclient", "-CAfile", str(trust), str(leaf)],
            capture_output=True, check=True, timeout=5,
        )
        validation = ssl.create_default_context(cafile=str(trust))
        validation.load_cert_chain(str(leaf), str(broker.key))
    install(broker.ca, ca)
    install(broker.certificate, cert)


def join(
    hostname: str, config: dict[str, object], broker: BrokerCredentials, stop: Event,
) -> bool:
    if broker.certificate.is_file() and broker.ca.is_file() and broker.key.is_file():
        return True
    code_file = Path(named(config["code_file"], maximum=4096))
    trust = Path(named(config["hub_ca"], maximum=4096))
    context = ssl.create_default_context(cafile=str(trust))
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    code = code_file.read_text(encoding="ascii").strip()
    request = certificate_request(hostname, broker.key)
    while not stop.is_set():
        try:
            result = request_join(context, hostname, code, request)
        except (OSError, http.client.HTTPException) as error:
            record("service", "join_failed", "failed", error=error, repeats=True)
            result = None
        if result and result.get("state") == "issued":
            accept(broker, result)
            return True
        stop.wait(10)
    return False
