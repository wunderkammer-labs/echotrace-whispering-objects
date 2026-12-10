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

from nodes.audio import Mixer, open_output
from nodes.beacons import Reading
from nodes.ble import BleScan
from nodes.content import ContentCache
from nodes.endpoint import NodeEndpoint
from nodes.fetch import ContentPoller, ContentWorker, MediaFetch
from nodes.health import fault, temperature_mc
from nodes.light import build as build_light
from nodes.playback import HEARD_SHARE
from nodes.runtime import Runtime
from nodes.sense import Beacons, Sense
from nodes.sensing import DistanceSource, Injected, open_source
from nodes.sound import Sound
from nodes.zones import ZoneSettings
from shared.mqtt_topics import HUB_CHANNELS, fields, named, topic
from shared.mqtt_transport import BrokerLink
from shared.runtime_config import broker_config, read_config

Feeder = Callable[[int, Injected], list[Reading]]


def section(cfg: dict[str, object], key: str) -> dict[str, object]:
    value = cfg.get(key)
    return {} if value is None else fields(value)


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


def beacons(feeder: Feeder | None, injected: Injected | None, scan: BleScan | None) -> Beacons:
    if feeder is not None and injected is not None:
        return lambda now_ms: feeder(now_ms, injected)
    if scan is not None:
        return lambda _now_ms: scan.drain()
    return lambda _now_ms: []


def sensing_fault(opening: bool, sense: Sense, scan: BleScan | None) -> bool:
    return opening or sense.failed or (scan is not None and scan.failure is not None)


def deployment(cfg: dict[str, object]) -> tuple[ZoneSettings, float]:
    share = cfg.get("heard_share", HEARD_SHARE)
    if isinstance(share, bool) or not isinstance(share, (int, float)) or not 0 < share <= 1:
        raise ValueError("heard_share must be a number above 0 and at most 1")
    return ZoneSettings.from_deployment(section(cfg, "signal")), float(share)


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
    source: DistanceSource
    if injected is not None:
        source, sensor_fault = injected, False
    else:
        source, sensor_fault = open_source(section(cfg, "sensor"))
    sink, audio_fault = open_output(section(cfg, "audio"))
    zone_settings, heard_share = deployment(cfg)
    sound = Sound(Mixer(sink), build_light(identity, section(cfg, "light")))
    sound.start()
    runtime = Runtime(
        endpoint,
        zone_settings,
        sound,
        cache,
        heard_share,
    )
    endpoint.audible = runtime.audible
    scanner = section(cfg, "scanner")
    scan = None if feeder is not None or scanner.get("device") == "none" else BleScan()
    if scan is not None:
        scan.start()
    sense = Sense(source, beacons(feeder, injected, scan))
    sense.start()
    stop = Event()
    for name in (signal.SIGINT, signal.SIGTERM):
        signal.signal(name, lambda _signum, _frame: stop.set())
    started = time.monotonic_ns() // 1_000_000
    worker = None if fetcher_used is None else ContentWorker(ContentPoller(cache, fetcher_used))
    if worker is not None:
        worker.start()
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
                            audio=audio_fault,
                            sensor=sensing_fault(sensor_fault, sense, scan),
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
            runtime.sense(sense.drain())
            if endpoint.lease.connected:
                runtime.apply(endpoint.settings)
            if worker is not None:
                worker.want(endpoint.manifest, endpoint.epochs.get("content_epoch"))
                endpoint.verified = list(worker.verified)
            runtime.tick(now)
    finally:
        sense.stop()
        if worker is not None:
            worker.stop()
        if scan is not None:
            scan.stop()
        link.close()
        sound.close()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", type=Path, required=True)
    args = parser.parse_args()
    serve(read_config(args.config), args.config.parent)


if __name__ == "__main__":
    main()
