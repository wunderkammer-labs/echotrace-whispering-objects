import os
import secrets
import shutil
import subprocess
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

from hub.services.assets import sync_directory
from shared.mqtt_topics import NODE_CHANNELS, NODE_ID, node_acl, topic


@dataclass(frozen=True)
class Certificate:
    certificate: Path
    key: Path


def openssl(*args: str) -> None:
    subprocess.run(
        ("openssl", *args),
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
        timeout=15,
    )


def issuer(directory: Path, name: str) -> Certificate:
    directory.mkdir(mode=0o700)
    certificate = Certificate(directory / "issuer.pem", directory / "issuer.key")
    openssl(
        "req",
        "-x509",
        "-newkey",
        "ec",
        "-pkeyopt",
        "ec_paramgen_curve:prime256v1",
        "-nodes",
        "-sha256",
        "-days",
        "3650",
        "-subj",
        f"/CN={name}",
        "-addext",
        "basicConstraints=critical,CA:TRUE",
        "-addext",
        "keyUsage=critical,keyCertSign,cRLSign",
        "-keyout",
        str(certificate.key),
        "-out",
        str(certificate.certificate),
    )
    certificate.key.chmod(0o600)
    for path in (certificate.key, certificate.certificate):
        with path.open("rb") as handle:
            os.fsync(handle.fileno())
    sync_directory(directory)
    return certificate


def leaf(
    directory: Path,
    name: str,
    authority: Certificate,
    *,
    server: bool,
    days: int = 365,
) -> Certificate:
    if name != "echotrace.local" and not NODE_ID.fullmatch(name):
        raise ValueError("Invalid certificate name")
    directory.mkdir(mode=0o700)
    result = Certificate(directory / "leaf.pem", directory / "leaf.key")
    with TemporaryDirectory(dir=directory) as scratch:
        request = Path(scratch) / "request.pem"
        extensions = Path(scratch) / "extensions"
        profile = "serverAuth" if server else "clientAuth"
        extensions.write_text(
            "basicConstraints=critical,CA:FALSE\nkeyUsage=critical,digitalSignature\n"
            f"extendedKeyUsage={profile}\n" + (f"subjectAltName=DNS:{name}\n" if server else "")
        )
        openssl(
            "req",
            "-new",
            "-newkey",
            "ec",
            "-pkeyopt",
            "ec_paramgen_curve:prime256v1",
            "-nodes",
            "-sha256",
            "-subj",
            f"/CN={name}",
            "-keyout",
            str(result.key),
            "-out",
            str(request),
        )
        openssl(
            "x509",
            "-req",
            "-sha256",
            "-in",
            str(request),
            "-CA",
            str(authority.certificate),
            "-CAkey",
            str(authority.key),
            "-set_serial",
            "0x" + secrets.token_hex(16),
            "-days",
            str(days),
            "-extfile",
            str(extensions),
            "-out",
            str(result.certificate),
        )
    result.key.chmod(0o600)
    for path in (result.key, result.certificate):
        with path.open("rb") as handle:
            os.fsync(handle.fileno())
    sync_directory(directory)
    return result


def broker_acl(roles: dict[str, str]) -> str:
    hub = ["user hub"]
    rules = []
    for node, role in sorted(roles.items()):
        node_rules = node_acl(node, role in {"mystery", "combined"})
        hub.extend(f"topic read {topic(node, channel)}" for channel in sorted(NODE_CHANNELS))
        hub.extend(f"topic write {rule.split()[-1]}" for rule in node_rules if " read " in rule)
        rules.extend([f"user {node}", *node_rules])
    return "\n".join([*hub, *rules, ""])


def broker_settings(
    host: str,
    port: int,
    ca: Path,
    cert: Certificate,
    acl: Path,
    crl: Path | None = None,
) -> str:
    paths = [ca, cert.certificate, cert.key, acl] + ([crl] if crl else [])
    if host not in {"0.0.0.0", "127.0.0.1", "::"} or not 1 <= port <= 65535:
        raise ValueError("Invalid broker listener")
    if any(not path.is_absolute() or any(ch.isspace() for ch in str(path)) for path in paths):
        raise ValueError("Invalid broker path")
    lines = [
        f"listener {port} {host}",
        "allow_anonymous false",
        "require_certificate true",
        "use_identity_as_username true",
        "use_username_as_clientid true",
        "tls_version tlsv1.2",
        f"cafile {ca}",
        f"certfile {cert.certificate}",
        f"keyfile {cert.key}",
        f"acl_file {acl}",
        "persistence false",
        "retain_available false",
        "max_packet_size 65792",
    ]
    if crl:
        lines.append(f"crlfile {crl}")
    return "\n".join(lines) + "\n"


def certificate_record(certificate: Path) -> tuple[str, str]:
    result = subprocess.run(
        ["openssl", "x509", "-noout", "-serial", "-enddate", "-in", str(certificate)],
        capture_output=True,
        text=True,
        check=True,
        timeout=5,
    )
    values = dict(line.split("=", 1) for line in result.stdout.splitlines())
    expiry = datetime.strptime(values["notAfter"], "%b %d %H:%M:%S %Y %Z")
    return values["serial"].upper(), expiry.strftime("%y%m%d%H%M%SZ")


def revocation_list(
    authority: Certificate, revoked: Iterable[tuple[str, Path]], output: Path,
) -> None:
    revoked_at = datetime.now(timezone.utc).strftime("%y%m%d%H%M%SZ")
    with TemporaryDirectory() as scratch:
        work = Path(scratch)
        lines = []
        for node, certificate in sorted(revoked):
            if not NODE_ID.fullmatch(node):
                raise ValueError("Invalid node identity")
            serial, expiry = certificate_record(certificate)
            lines.append(f"R\t{expiry}\t{revoked_at}\t{serial}\tunknown\t/CN={node}\n")
        (work / "index.txt").write_text("".join(lines))
        (work / "crlnumber").write_text(secrets.token_hex(8).upper() + "\n")
        (work / "openssl.cnf").write_text(
            "[ca]\ndefault_ca=local\n[local]\n"
            f"database={work / 'index.txt'}\ncrlnumber={work / 'crlnumber'}\n"
            "default_md=sha256\ndefault_crl_days=3650\n"
        )
        staged = work / "revoked.pem"
        openssl(
            "ca",
            "-gencrl",
            "-config",
            str(work / "openssl.cnf"),
            "-cert",
            str(authority.certificate),
            "-keyfile",
            str(authority.key),
            "-out",
            str(staged),
        )
        with staged.open("rb") as handle:
            os.fsync(handle.fileno())
        temporary = output.with_name(f".{output.name}.{uuid4()}")
        shutil.copyfile(staged, temporary)
        temporary.chmod(0o644)
        os.replace(temporary, output)
        sync_directory(output.parent)
