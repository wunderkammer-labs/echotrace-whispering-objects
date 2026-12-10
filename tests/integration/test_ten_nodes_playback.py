import contextlib
import hashlib
import json
import sqlite3
import sys
import time
from pathlib import Path
from uuid import UUID, uuid4

import psutil
import pytest

from hub.db.store import connect, migrate
from hub.services.exhibit import Exhibit
from hub.services.generation import Generations, durable_text
from hub.services.time import Moment
from hub.trust import broker_acl, broker_settings, issuer, leaf
from sim.rig import wav_bytes
from tests.integration.transport_fixture import port, require, running, wait_port

pytestmark = pytest.mark.slow

NODES = [f"node-{index:02d}" for index in range(1, 11)]
BUDGET_BYTES = 96 << 20
TRACE = Path("sim/traces/ten-objects.trace")
WAV = wav_bytes(4)
DIGEST = hashlib.sha256(WAV).hexdigest()


def seed(db: sqlite3.Connection, story: str) -> list[str]:
    language = str(UUID(int=101))
    db.execute("INSERT INTO story(id,name) VALUES (?,'Playable ten')", (story,))
    db.execute(
        "INSERT INTO language(id,story_id,tag,name,published) VALUES (?,?,'en','English',1)",
        (language, story),
    )
    db.execute("UPDATE story SET main_language_id=? WHERE id=?", (language, story))
    db.execute(
        "UPDATE installation SET story_id=?,timezone='America/Detroit',"
        "clock_confirmed=1 WHERE id=1",
        (story,),
    )
    db.execute("INSERT INTO asset VALUES (?,1,'audio/wav',0)", (DIGEST,))
    mystery = str(UUID(int=102))
    db.execute(
        "INSERT INTO object(id,story_id,public_id,role,name,position,added_ms)"
        " VALUES (?,?,'mystery','mystery','Mystery',0,0)",
        (mystery, story),
    )
    db.execute("INSERT INTO node VALUES ('node-00','combined','2.0.0','fixture-0',0)")
    db.execute("INSERT INTO object_node VALUES (?, 'node-00')", (mystery,))
    for purpose, revision in (("general", 103), ("conclusion", 104)):
        db.execute(
            "INSERT INTO content_revision VALUES (?,?,?,?,?,?,?,?,0,1)",
            (str(UUID(int=revision)), story, mystery, language, purpose, *[DIGEST] * 3),
        )
    tokens: list[str] = []
    for index, node in enumerate(NODES, start=1):
        object_id = str(UUID(int=200 + index))
        token = str(UUID(int=300 + index))
        db.execute(
            "INSERT INTO object(id,story_id,public_id,role,name,position,added_ms)"
            " VALUES (?,?,?,?,?,?,0)",
            (object_id, story, node, "whisper", f"Object {index}", index),
        )
        db.execute(
            "INSERT INTO node VALUES (?,'whisper','2.0.0',?,0)", (node, f"fixture-{index}")
        )
        db.execute("INSERT INTO object_node VALUES (?,?)", (object_id, node))
        db.execute(
            "INSERT INTO content_revision VALUES (?,?,?,?,?,?,?,?,0,1)",
            (
                str(UUID(int=400 + index)),
                story,
                object_id,
                language,
                "whisper",
                DIGEST,
                DIGEST,
                DIGEST,
            ),
        )
        db.execute("INSERT INTO token(id,number) VALUES (?,?)", (token, f"{index:02d}"))
        db.execute(
            "INSERT INTO token_pairing VALUES (?,?,?)",
            (token, f"t{index}", f"n{index}"),
        )
        tokens.append(token)
    exhibit = Exhibit(db)
    moment = Moment(1_780_000_000_000, 1_000, str(uuid4()), True)
    exhibit.open(str(uuid4()), moment)
    return [
        exhibit.check_out(str(uuid4()), token, language, moment) for token in tokens
    ]


def test_ten_node_processes_play_from_traces_within_the_node_budget(tmp_path: Path) -> None:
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
        cache = tmp_path / f"cache-{node}"
        cache.mkdir()
        (cache / DIGEST).write_bytes(WAV)
        config = {
            "node_id": node,
            "broker": client_config(node),
            "replay": {"trace": str(TRACE.resolve()), "node": node},
            "sensor": {"device": "none"},
            "audio": {"device": "null"},
            "cache": str(cache),
        }
        path = tmp_path / f"{node}.json"
        path.write_text(json.dumps(config))
        node_files.append(path)

    def playing() -> int:
        with contextlib.closing(connect(active / "hub.db", readonly=True)) as view:
            row = view.execute(
                "SELECT count(DISTINCT object_id) FROM playback_fact"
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
                            [sys.executable, "-m", "sim.node_main", "--config", str(path)],
                            tmp_path / f"play-{index}.log",
                        )
                    )
                    for index, path in enumerate(node_files)
                ]
                deadline = time.monotonic() + 30
                while time.monotonic() < deadline and playing() < len(NODES):
                    time.sleep(0.1)
                assert playing() == len(NODES), (tmp_path / "play-0.log").read_text()
                peaks = {child.pid: 0 for child in children}
                for _ in range(60):
                    for child in children:
                        with contextlib.suppress(psutil.NoSuchProcess):
                            process = psutil.Process(child.pid)
                            peaks[child.pid] = max(
                                peaks[child.pid], process.memory_info().rss
                            )
                    time.sleep(0.025)
    print(f"ten playing node processes, highest peak {max(peaks.values())} bytes")
    assert max(peaks.values()) < BUDGET_BYTES
