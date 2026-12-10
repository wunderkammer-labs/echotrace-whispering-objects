import argparse
import resource
import shutil
import signal
import sys
import time
from pathlib import Path
from queue import Empty
from threading import Event

from nodes.endpoint import NodeEndpoint
from shared.mqtt_topics import HUB_CHANNELS, named, topic
from shared.mqtt_transport import BrokerLink
from shared.runtime_config import broker_config, read_config


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", type=Path, required=True)
    args = parser.parse_args()
    cfg = read_config(args.config)
    identity = named(cfg["node_id"])
    link = BrokerLink(
        identity,
        broker_config(cfg["broker"]),
        [topic(identity, c) for c in HUB_CHANNELS],
    )
    endpoint = NodeEndpoint(identity, link.publish)
    stop = Event()
    for name in (signal.SIGINT, signal.SIGTERM):
        signal.signal(name, lambda _signum, _frame: stop.set())
    started = time.monotonic_ns() // 1_000_000
    next_health = started
    next_lease = started
    link.start()
    try:
        while not stop.is_set():
            now = time.monotonic_ns() // 1_000_000
            try:
                if not link.connected.is_set():
                    endpoint.connected = False
                    endpoint.lease.disconnect()
                elif not endpoint.connected or now - endpoint.last_hub_ms >= (
                    20_000 if endpoint.lease.connected else 2000
                ):
                    endpoint.hello(now)
                if endpoint.lease.connected and now >= next_health:
                    next_health = now + 15_000
                    usage = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
                    endpoint.health(
                        now,
                        uptime_s=(now - started) // 1000,
                        disk_free_bytes=shutil.disk_usage(args.config.parent).free,
                        memory_used_bytes=usage * (1 if sys.platform == "darwin" else 1024),
                    )
                if endpoint.lease.connected and now >= next_lease:
                    next_lease = now + 1000
                    endpoint.request_lease(now)
                if endpoint.lease.connected:
                    endpoint.events.ready(now)
                path, data, retained = link.incoming.get(timeout=0.05)
                endpoint.receive(path, data, now, retained)
            except (Empty, ValueError, ConnectionError):
                continue
    finally:
        link.close()


if __name__ == "__main__":
    main()
