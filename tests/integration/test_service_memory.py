import contextlib
import json
import os
import subprocess
import sys
import threading
import time
from collections.abc import Iterator
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

import psutil
import pytest

from hub.db.store import connect, migrate
from hub.proxy import nginx_config
from hub.services.generation import Generations, durable_text
from hub.trust import broker_acl, broker_settings, issuer, leaf
from sim.memory import MIB, group_resident_bytes
from tests.integration.transport_fixture import (
    port,
    require,
    running,
    wait_port,
    wait_socket,
)

pytestmark = pytest.mark.slow

BUDGET_MIB = {"core": 160, "web": 160, "proxy": 32, "broker": 48, "node": 96}
APPLICATION_BUDGET_MIB = 688
SAMPLE_SECONDS = 3.0


class PeakSampler:
    def __init__(self, processes: dict[str, subprocess.Popen[bytes]]) -> None:
        self.processes = {name: psutil.Process(child.pid) for name, child in processes.items()}
        self.peaks = dict.fromkeys(processes, 0)
        self.concurrent = 0
        self.stopped = threading.Event()
        self.thread = threading.Thread(target=self.sample, daemon=True)

    def sample(self) -> None:
        while not self.stopped.is_set():
            current = {name: group_resident_bytes(proc) for name, proc in self.processes.items()}
            for name, resident in current.items():
                self.peaks[name] = max(self.peaks[name], resident)
            self.concurrent = max(self.concurrent, sum(current.values()))
            time.sleep(0.02)

    @contextlib.contextmanager
    def active(self) -> Iterator["PeakSampler"]:
        self.thread.start()
        try:
            yield self
        finally:
            self.stopped.set()
            self.thread.join(timeout=2)


def wait_ready(database: Path) -> None:
    deadline = time.monotonic() + 5
    with contextlib.closing(connect(database, readonly=True)) as view:
        while time.monotonic() < deadline:
            seen = view.execute(
                "SELECT 1 FROM node_state WHERE node_id='n1' AND seen_mono_ms IS NOT NULL"
            ).fetchone()
            if seen is not None:
                return
            time.sleep(0.025)
    raise AssertionError("Node did not reconcile before the test deadline")


def test_concurrent_services_stay_inside_their_budgets(tmp_path: Path) -> None:
    mosquitto = require("mosquitto")
    nginx = require("nginx")
    server_ca = issuer(tmp_path / "server-ca", "test server root")
    client_ca = issuer(tmp_path / "client-ca", "test client root")
    nodes_ca = issuer(tmp_path / "nodes-ca", "test node issuer")
    broker_server = leaf(tmp_path / "broker", "localhost", server_ca, server=True)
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
        broker_settings("127.0.0.1", listening, client_ca.certificate, broker_server, acl)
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
    gunicorn = str(Path(sys.executable).with_name("gunicorn"))
    web_env = {**os.environ, "ECHOTRACE_STATE_ROOT": str(root.root)}
    listen = (port(), port(), port())

    with TemporaryDirectory(prefix="et-web-", dir="/tmp") as short:
        bind = Path(short) / "web.sock"
        proxy_file = tmp_path / "nginx.conf"
        proxy_file.write_text(
            nginx_config(
                tmp_path, bind, staff, nodes_ca.certificate, host="127.0.0.1", ports=listen
            )
        )
        web_cmd = [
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
        ]
        with contextlib.ExitStack() as stack:
            broker = stack.enter_context(
                running([mosquitto, "-c", str(broker_file)], tmp_path / "broker.log")
            )
            wait_port(listening)
            core = stack.enter_context(
                running(
                    [sys.executable, "-m", "hub.main", "--config", str(core_config)],
                    tmp_path / "core.log",
                )
            )
            node = stack.enter_context(
                running(
                    [sys.executable, "-m", "nodes.main", "--config", str(node_config)],
                    tmp_path / "node.log",
                )
            )
            web = stack.enter_context(running(web_cmd, tmp_path / "web.log", env=web_env))
            wait_socket(bind)
            proxy = stack.enter_context(
                running([nginx, "-c", str(proxy_file), "-g", "daemon off;"], tmp_path / "proxy.log")
            )
            for target in listen:
                wait_port(target)
            sampler = PeakSampler(
                {"broker": broker, "core": core, "node": node, "web": web, "proxy": proxy}
            )
            with sampler.active():
                wait_ready(active / "hub.db")
                time.sleep(SAMPLE_SECONDS)

    profile = {name: round(peak / MIB, 1) for name, peak in sampler.peaks.items()}
    profile["concurrent"] = round(sampler.concurrent / MIB, 1)
    print("service memory profile (MiB):", json.dumps(profile, sort_keys=True))
    for name, limit in BUDGET_MIB.items():
        assert 0 < sampler.peaks[name] <= limit * MIB, (name, profile)
    assert sampler.concurrent <= APPLICATION_BUDGET_MIB * MIB, profile
