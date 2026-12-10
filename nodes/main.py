import argparse
import resource
import shutil
import signal
import sys
import time
from collections.abc import Callable
from pathlib import Path
from queue import Empty
from threading import Event

from nodes.audio import Mixer, NullOutput, SoundDeviceOutput
from nodes.ble import BleScan
from nodes.content import ContentCache
from nodes.endpoint import NodeEndpoint
from nodes.fetch import MediaFetch
from nodes.fetch import sync as sync_content
from nodes.health import fault, temperature_mc
from nodes.light import build as build_light
from nodes.runtime import Runtime
from nodes.sensing import FixedFar, Injected
from nodes.sensing import build as build_sensor
from nodes.zones import ZoneSettings
from shared.mqtt_topics import HUB_CHANNELS, fields, named, topic
from shared.mqtt_transport import BrokerLink
from shared.runtime_config import broker_config, read_config

Feeder = Callable[[int, int, Runtime, Injected], None]


def section(cfg: dict[str, object], key: str) -> dict[str, object]:
    value = cfg.get(key)
    return {} if value is None else fields(value)


def output(cfg: dict[str, object]) -> NullOutput | SoundDeviceOutput:
    audio = section(cfg, "audio")
    if audio.get("device") == "sounddevice":
        device = audio.get("name")
        return SoundDeviceOutput(device if isinstance(device, str) else None)
    return NullOutput()


def fetcher(cfg: dict[str, object]) -> MediaFetch | None:
    media = section(cfg, "media")
    if not media:
        return None
    return MediaFetch(
        named(media["base_url"]),
        Path(named(media["ca"])),
        Path(named(media["certificate"])),
        Path(named(media["key"])),
    )


def serve(cfg: dict[str, object], base: Path, feeder: Feeder | None = None) -> None:
    identity = named(cfg["node_id"])
    link = BrokerLink(
        identity,
        broker_config(cfg["broker"]),
        [topic(identity, c) for c in HUB_CHANNELS],
    )
    endpoint = NodeEndpoint(identity, link.publish)
    fetcher_used = fetcher(cfg)
    cache_root = cfg.get("cache")
    cache_path = (
        Path(named(cache_root, maximum=4096))
        if cache_root is not None
        else base / "content"
    )
    cache = ContentCache(cache_path)
    injected = Injected() if feeder is not None else None
    runtime = Runtime(
        endpoint,
        ZoneSettings(),
        injected if injected is not None else build_sensor(section(cfg, "sensor")),
        Mixer(output(cfg)),
        build_light(identity, section(cfg, "light")),
        cache,
    )
    endpoint.audible = runtime.audible
    scanner = section(cfg, "scanner")
    scan = None if feeder is not None or scanner.get("device") == "none" else BleScan()
    if scan is not None:
        scan.start()
    stop = Event()
    for name in (signal.SIGINT, signal.SIGTERM):
        signal.signal(name, lambda _signum, _frame: stop.set())
    started = time.monotonic_ns() // 1_000_000
    content_epoch: object = None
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
                    free = shutil.disk_usage(base).free
                    endpoint.health(
                        now,
                        uptime_s=(now - started) // 1000,
                        disk_free_bytes=free,
                        memory_used_bytes=usage * (1 if sys.platform == "darwin" else 1024),
                        temp_mc=temperature_mc(),
                        fault=fault(
                            audio=False,
                            sensor=section(cfg, "sensor").get("device") == "vl53l1x"
                            and isinstance(runtime.source, FixedFar),
                            storage_free=free if free > 0 else -1,
                        ),
                    )
                if endpoint.lease.connected and now >= next_lease:
                    next_lease = now + 1000
                    endpoint.request_lease(now)
                if endpoint.lease.connected:
                    endpoint.events.ready(now)
                path, data, retained = link.incoming.get(timeout=0.05)
                endpoint.receive(path, data, now, retained)
            except (Empty, ValueError, ConnectionError):
                pass
            if scan is not None:
                for reading in scan.drain():
                    runtime.beacon(reading.token, reading.rssi, now)
            if feeder is not None and injected is not None:
                feeder(now - started, now, runtime, injected)
            if endpoint.lease.connected:
                runtime.apply(endpoint.settings)
            if fetcher_used is not None and endpoint.epochs.get("content_epoch") != content_epoch:
                content_epoch = endpoint.epochs.get("content_epoch")
                endpoint.verified = sync_content(cache, endpoint.manifest, fetcher_used)
            runtime.tick(now)
    finally:
        if scan is not None:
            scan.stop()
        link.close()
        runtime.mixer.close()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", type=Path, required=True)
    args = parser.parse_args()
    serve(read_config(args.config), args.config.parent)


if __name__ == "__main__":
    main()
