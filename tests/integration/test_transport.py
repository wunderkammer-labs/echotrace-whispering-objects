import http.client
import os
import socket
import ssl
import sys
from io import BytesIO
from pathlib import Path
from queue import Empty
from tempfile import TemporaryDirectory
from uuid import uuid4

import pytest

from hub.db.store import connect, migrate
from hub.proxy import nginx_config
from hub.services.assets import write_asset
from hub.services.generation import Generations, durable_text
from hub.trust import broker_acl, broker_settings, issuer, leaf
from nodes.fetch import MediaFetch
from shared.mqtt_topics import topic
from shared.mqtt_transport import BrokerCredentials, BrokerLink
from tests.integration.transport_fixture import (
    local_host,
    port,
    require,
    running,
    wait_port,
    wait_socket,
)

pytestmark = pytest.mark.slow


def test_mqtt_tls_binds_a_node_to_its_own_topics(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    mosquitto = require("mosquitto")
    local_host(monkeypatch)
    server_ca = issuer(tmp_path / "server-ca", "test server root")
    node_ca = issuer(tmp_path / "node-ca", "test node issuer")
    server = leaf(tmp_path / "server", "echotrace.local", server_ca, server=True)
    acl = tmp_path / "acl"
    acl.write_text(broker_acl({"n1": "whisper", "n2": "mystery"}))
    target = port()
    cfg = tmp_path / "broker.conf"
    cfg.write_text(broker_settings("127.0.0.1", target, node_ca.certificate, server, acl))

    def link(identity: str, paths: list[str]) -> BrokerLink:
        client_cert = leaf(tmp_path / identity, identity, node_ca, server=False)
        return BrokerLink(
            identity,
            BrokerCredentials(
                "echotrace.local",
                target,
                server_ca.certificate,
                client_cert.certificate,
                client_cert.key,
            ),
            paths,
        )

    hub = link("hub", [topic("n1", "hello"), topic("n2", "hello")])
    n1 = link("n1", [topic("n2", "sync")])
    with running([mosquitto, "-c", str(cfg)], tmp_path / "broker.log"):
        wait_port(target)
        try:
            hub.start()
            n1.start()
            assert hub.connected.wait(3) and n1.connected.wait(3)
            n1.publish(topic("n1", "hello"), b"authorised", 1)
            assert hub.incoming.get(timeout=3)[1] == b"authorised"
            n1.publish(topic("n2", "hello"), b"wrong producer", 1)
            with pytest.raises(Empty):
                hub.incoming.get(timeout=0.25)
            hub.publish(topic("n2", "sync"), b"wrong destination", 1)
            with pytest.raises(Empty):
                n1.incoming.get(timeout=0.25)
            no_identity = ssl.create_default_context(cafile=str(server_ca.certificate))
            with pytest.raises(ssl.SSLError):
                with socket.create_connection(("127.0.0.1", target)) as raw:
                    with no_identity.wrap_socket(raw, server_hostname="echotrace.local") as tls:
                        tls.send(b"\x00")
                        tls.recv(1)
            with pytest.raises(ssl.SSLCertVerificationError, match="mismatch"):
                with socket.create_connection(("127.0.0.1", target)) as raw:
                    no_identity.wrap_socket(raw, server_hostname="wrong.local")
        finally:
            n1.close()
            hub.close()


def test_nginx_separates_public_http_staff_and_private_node_media(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    nginx = require("nginx")
    local_host(monkeypatch)
    server_ca = issuer(tmp_path / "server-ca", "test server root")
    nodes_ca = issuer(tmp_path / "nodes-ca", "test node issuer")
    server = leaf(tmp_path / "server", "echotrace.local", server_ca, server=True)
    node = leaf(tmp_path / "n1", "n1", nodes_ca, server=False)
    generations = Generations(tmp_path / "data")
    current = str(uuid4())
    generation = generations.directory / current
    generation.mkdir()
    durable_text(generations.pointer, current + "\n")
    db = connect(generation / "hub.db")
    migrate(db)
    media = b"fixture whisper media"
    digest, size = write_asset(generation / "assets", BytesIO(media), 4096)
    db.execute("INSERT INTO asset VALUES (?,?,'audio/wav',0)", (digest, size))
    db.execute("INSERT INTO story(id,name) VALUES ('s','Example')")
    db.execute("UPDATE installation SET story_id='s'")
    db.execute("INSERT INTO language(id,story_id,name,published) VALUES ('l','s','English',1)")
    db.execute(
        "INSERT INTO object VALUES ('o','s','example','whisper','Example','',1,0,NULL)",
    )
    db.execute("INSERT INTO node VALUES ('n1','whisper','2.0.0','cert',0)")
    db.execute("INSERT INTO object_node VALUES ('o','n1')")
    db.execute(
        "INSERT INTO content_revision VALUES ('c','s','o','l','whisper',?,NULL,NULL,0,1)",
        (digest,),
    )
    db.close()
    listen = (port(), port(), port())
    cfg = tmp_path / "nginx.conf"
    tls = ssl.create_default_context(cafile=str(server_ca.certificate))
    node_tls = ssl.create_default_context(cafile=str(server_ca.certificate))
    node_tls.load_cert_chain(node.certificate, node.key)
    resource = f"/node/v1/content/{digest}"

    def status(http: http.client.HTTPConnection, method: str, path: str) -> tuple[int, bytes]:
        try:
            http.request(
                method,
                path,
                headers={
                    "Host": "echotrace.local",
                    "X-Echotrace-Channel": "node",
                    "X-Echotrace-Node": "n1",
                },
            )
            received = http.getresponse()
            return received.status, received.read()
        finally:
            http.close()

    with TemporaryDirectory(prefix="et-web-", dir="/tmp") as short:
        bind = Path(short) / "web.sock"
        cfg.write_text(
            nginx_config(
                tmp_path, bind, server, nodes_ca.certificate, host="127.0.0.1", ports=listen
            )
        )
        env = {**os.environ, "ECHOTRACE_STATE_ROOT": str(generations.root)}
        gunicorn = str(Path(sys.executable).with_name("gunicorn"))
        with running(
            [
                gunicorn,
                "--bind",
                f"unix:{bind}",
                "--umask",
                "7",
                "--workers",
                "1",
                "--worker-class",
                "gthread",
                "--threads",
                "4",
                "hub.dashboard.gateway:from_environment()",
            ],
            tmp_path / "web.log",
            env=env,
        ):
            wait_socket(bind)
            assert bind.stat().st_mode & 0o007 == 0
            with running([nginx, "-c", str(cfg), "-g", "daemon off;"], tmp_path / "proxy.log"):
                for target in listen:
                    wait_port(target)
                assert (
                    status(http.client.HTTPConnection("echotrace.local", listen[0]), "GET", "/")[0]
                    == 308
                )
                assert (
                    status(
                        http.client.HTTPConnection("echotrace.local", listen[0]),
                        "POST",
                        "/",
                    )[0]
                    == 404
                )
                assert (
                    status(
                        http.client.HTTPSConnection("echotrace.local", listen[1], context=tls),
                        "GET",
                        resource,
                    )[0]
                    == 404
                )
                staff_https = http.client.HTTPSConnection("echotrace.local", listen[1], context=tls)
                assert status(staff_https, "GET", "/setup")[0] == 200
                for method, path in (("GET", "/setup"), ("GET", "/login"), ("POST", "/setup")):
                    plain = http.client.HTTPConnection("echotrace.local", listen[0])
                    assert status(plain, method, path)[0] == 404, (method, path)
                assert status(
                    http.client.HTTPSConnection("echotrace.local", listen[2], context=node_tls),
                    "GET",
                    resource,
                ) == (200, media)
                fetcher = MediaFetch(
                    f"https://echotrace.local:{listen[2]}",
                    server_ca.certificate,
                    Path(node.certificate),
                    Path(node.key),
                )
                assert b"".join(fetcher(digest)) == media
