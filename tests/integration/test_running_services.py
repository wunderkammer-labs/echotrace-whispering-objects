import contextlib
import json
import sys
import time
from pathlib import Path
from uuid import uuid4

import pytest

from hub.db.store import connect, migrate
from hub.services.generation import Generations, durable_text
from hub.trust import broker_acl, broker_settings, issuer, leaf
from tests.integration.transport_fixture import port, require, running, wait_port

pytestmark = pytest.mark.slow


def test_coordinator_and_node_reconcile_over_a_real_broker(
    tmp_path: Path,
) -> None:
    mosquitto = require("mosquitto")
    server_ca = issuer(tmp_path / "server-ca", "test server root")
    client_ca = issuer(tmp_path / "client-ca", "test client root")
    server = leaf(tmp_path / "server", "localhost", server_ca, server=True)
    staff = leaf(tmp_path / "staff", "echotrace.local", server_ca, server=True)
    root = Generations(tmp_path / "state")
    current = str(uuid4())
    active = root.directory / current
    active.mkdir()
    durable_text(root.pointer, current + "\n")
    with contextlib.closing(connect(active / "hub.db")) as db:
        migrate(db)
        db.execute("INSERT INTO node VALUES ('n1','combined','2.0.0','fixture',0)")
    listening = port()
    acl = tmp_path / "acl"
    acl.write_text(broker_acl({"n1": "combined"}))
    broker_file = tmp_path / "mqtt.conf"
    broker_file.write_text(
        broker_settings("127.0.0.1", listening, client_ca.certificate, server, acl)
    )

    def client_config(identity: str) -> dict[str, object]:
        cert = leaf(tmp_path / identity, identity, client_ca, server=False)
        return {
            "host": "localhost",
            "port": listening,
            "ca": str(server_ca.certificate),
            "certificate": str(cert.certificate),
            "key": str(cert.key),
        }

    core_config = tmp_path / "hub.json"
    core_config.write_text(
        json.dumps(
            {
                "state_root": str(root.root),
                "broker": client_config("hub"),
                "staff_tls": {
                    "ca": str(server_ca.certificate),
                    "certificate": str(staff.certificate),
                },
            }
        )
    )
    node_config = tmp_path / "node.json"
    node_config.write_text(json.dumps({"node_id": "n1", "broker": client_config("n1")}))

    def wait_ready(*, prior_boot: str | None = None) -> str:
        deadline = time.monotonic() + 5
        with contextlib.closing(connect(active / "hub.db", readonly=True)) as view:
            while time.monotonic() < deadline:
                row = view.execute(
                    "SELECT boot FROM node_state WHERE node_id='n1' AND seen_mono_ms IS NOT NULL"
                ).fetchone()
                if row is not None and row[0] != prior_boot:
                    return str(row[0])
                time.sleep(0.025)
        raise AssertionError("Node did not reconcile before the test deadline")

    core_cmd = [sys.executable, "-m", "hub.main", "--config", str(core_config)]
    node_cmd = [sys.executable, "-m", "nodes.main", "--config", str(node_config)]
    with running([mosquitto, "-c", str(broker_file)], tmp_path / "broker.log"):
        wait_port(listening)
        with running(core_cmd, tmp_path / "core.log"):
            with running(node_cmd, tmp_path / "node.log"):
                boot = wait_ready()
            with running(node_cmd, tmp_path / "node2.log"):
                assert wait_ready(prior_boot=boot) != boot
