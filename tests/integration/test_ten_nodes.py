import contextlib
import json
import sqlite3
import sys
import time
from pathlib import Path
from uuid import uuid4

import psutil
import pytest

from hub.db.store import connect, migrate
from hub.services.generation import Generations, durable_text
from hub.trust import broker_acl, broker_settings, issuer, leaf
from tests.integration.transport_fixture import port, require, running, wait_port

pytestmark = pytest.mark.slow

NODES = [f"node-{index:02d}" for index in range(1, 11)]
BUDGET_BYTES = 96 << 20


def seed(db: sqlite3.Connection, story: str) -> None:
    db.execute("INSERT INTO story(id,name) VALUES (?,'Ten object fixture')", (story,))
    db.execute("UPDATE installation SET story_id=?,clock_confirmed=1 WHERE id=1", (story,))
    for index, node in enumerate(NODES, start=1):
        object_id = str(uuid4())
        db.execute(
            "INSERT INTO object(id,story_id,public_id,role,name,position,added_ms)"
            " VALUES (?,?,?,?,?,?,0)",
            (object_id, story, node, "whisper", f"Object {index}", index),
        )
        db.execute(
            "INSERT INTO node VALUES (?,'whisper','2.0.0',?,0)", (node, f"fixture-{index}")
        )
        db.execute("INSERT INTO object_node VALUES (?,?)", (object_id, node))


def test_ten_node_processes_reconcile_inside_the_node_budget(tmp_path: Path) -> None:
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
        seed(db, str(uuid4()))

    listening = port()
    acl = tmp_path / "acl"
    acl.write_text(broker_acl({node: "whisper" for node in NODES}))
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
    node_files: list[Path] = []
    for node in NODES:
        config = {
            "node_id": node,
            "broker": client_config(node),
            "scanner": {"device": "none"},
            "sensor": {"device": "none"},
            "audio": {"device": "null"},
            "cache": str(tmp_path / f"cache-{node}"),
        }
        path = tmp_path / f"{node}.json"
        path.write_text(json.dumps(config))
        node_files.append(path)

    def reconciled() -> int:
        with contextlib.closing(connect(active / "hub.db", readonly=True)) as view:
            row = view.execute(
                "SELECT count(*) FROM node_state WHERE seen_mono_ms IS NOT NULL"
            ).fetchone()
        return int(row[0])

    core_cmd = [sys.executable, "-m", "hub.main", "--config", str(core_config)]
    with running([mosquitto, "-c", str(broker_file)], tmp_path / "broker.log"):
        wait_port(listening)
        with running(core_cmd, tmp_path / "core.log"):
            with contextlib.ExitStack() as stack:
                children = [
                    stack.enter_context(
                        running(
                            [sys.executable, "-m", "nodes.main", "--config", str(path)],
                            tmp_path / f"node-{index}.log",
                        )
                    )
                    for index, path in enumerate(node_files)
                ]
                deadline = time.monotonic() + 20
                while time.monotonic() < deadline:
                    if reconciled() == len(NODES):
                        break
                    time.sleep(0.05)
                assert reconciled() == len(NODES)
                peaks = {child.pid: 0 for child in children}
                for _ in range(80):
                    for child in children:
                        with contextlib.suppress(psutil.NoSuchProcess):
                            process = psutil.Process(child.pid)
                            peaks[child.pid] = max(
                                peaks[child.pid], process.memory_info().rss
                            )
                    time.sleep(0.025)
    print(f"ten node processes, highest peak {max(peaks.values())} bytes")
    assert max(peaks.values()) < BUDGET_BYTES
