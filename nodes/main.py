import argparse
import json
import os
import resource
import shutil
import signal
import sys
import time
from collections.abc import Callable
from pathlib import Path
from queue import Empty
from threading import Event, Thread

from hub import __version__
from hub.services.generation import Generations
from nodes.audio import Mixer, open_output
from nodes.beacons import Reading
from nodes.ble import BleScan
from nodes.content import ContentCache
from nodes.endpoint import NodeEndpoint
from nodes.fetch import ContentPoller, ContentWorker, MediaFetch
from nodes.health import fault, temperature_mc
from nodes.light import build as build_light
from nodes.playback import HEARD_SHARE
from nodes.provision import join
from nodes.reader import FakeReader, RecoveringReader
from nodes.record_store import RecordStore
from nodes.records import Forwarder
from nodes.runtime import Runtime
from nodes.sense import Beacons, Sense
from nodes.sensing import DistanceSource, Injected, open_source
from nodes.software_update import RETRY_MS
from nodes.software_update import request as request_software
from nodes.sound import Sound
from nodes.system_evidence import SystemEvidence
from nodes.zones import ZoneSettings
from shared import device_snapshot
from shared.incidents import RECORDER, capture_program_errors, record
from shared.mqtt_topics import HUB_CHANNELS, ROLES, fields, named, topic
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


class Changes:
    def __init__(self) -> None:
        self.known: dict[str, object] = {}

    def new(self, key: str, value: object) -> bool:
        changed = key not in self.known or self.known[key] != value
        self.known[key] = value
        return changed


def open_records(
    cache: Path, send: Callable[[dict[str, object]], None], role: str,
) -> Forwarder:
    forwarder = Forwarder(
        RecordStore(cache.with_name(f"{cache.name}-diagnostics.db"), RECORDER), RECORDER, send,
    )
    forwarder.started()
    record(
        "service", "service_started", "ok", release=__version__, role=role,
        python=sys.version.split()[0],
    )
    return forwarder


def evidence(
    cache: Path, cfg: dict[str, object], endpoint: NodeEndpoint,
) -> SystemEvidence:
    def in_use() -> str:
        return json.dumps({
            "object": endpoint.object_id, "story": endpoint.story, "role": endpoint.role,
            "exhibit_open": endpoint.exhibit_open, "epochs": endpoint.epochs,
            "settings": endpoint.settings, "recordings": endpoint.manifest,
            "visits": endpoint.visits, "downloaded": endpoint.verified,
            "waiting_events": len(endpoint.events.pending),
        }, indent=2, sort_keys=True, default=str) + "\n"

    def files() -> str:
        rows = [
            f"{path.name} {path.stat().st_size}"
            for path in sorted(cache.iterdir()) if path.is_file()
        ]
        return "\n".join(["digest bytes", *rows]) + "\n"

    return SystemEvidence(
        cache.with_name(f"{cache.name}-journal-place"),
        lambda: device_snapshot.collect((
            ("settings-in-use", in_use),
            ("configuration", lambda: json.dumps(cfg, indent=2, sort_keys=True) + "\n"),
        )),
        lambda: device_snapshot.written("content-files", files),
    )


def content_root(cfg: dict[str, object], base: Path) -> Path:
    saved = cfg.get("cache")
    return base / "content" if saved is None else Path(named(saved, maximum=4096))


def serve(cfg: dict[str, object], base: Path, feeder: Feeder | None = None) -> None:
    endpoints: list[NodeEndpoint] = []

    def send(body: dict[str, object]) -> None:
        endpoint = endpoints[0]
        endpoint.publish("diagnostics", body, scope=endpoint.lease.scope)

    records = open_records(content_root(cfg, base), send, str(cfg.get("role") or "whisper"))
    try:
        run(cfg, base, feeder, records, endpoints)
    except BaseException as error:
        record("service", "service_failed", "failed", error=error)
        records.flush(everything=True)
        records.store.close()
        raise
    record("service", "service_stopped", "ok")
    records.stopped()


def run(
    cfg: dict[str, object], base: Path, feeder: Feeder | None, records: Forwarder,
    endpoints: list[NodeEndpoint],
) -> None:
    identity = named(cfg["node_id"])
    link = BrokerLink(
        identity,
        broker_config(cfg["broker"]),
        [topic(identity, c) for c in HUB_CHANNELS],
    )
    endpoint = NodeEndpoint(identity, link.publish)
    endpoints.append(endpoint)
    endpoint.on_records = records.acknowledged
    changes = Changes()
    role = cfg.get("role")
    if role is not None:
        role = named(role, maximum=16)
        if role not in ROLES:
            raise ValueError("Unknown node role")
        endpoint.role = role
    fetcher_used = fetcher(cfg)
    cache = ContentCache(content_root(cfg, base))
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
        role=str(endpoint.role or "whisper"),
    )
    endpoint.audible = runtime.audible
    endpoint.on_placement = runtime.play
    endpoint.gallery_samples = runtime.gallery_samples
    endpoint.gallery_reset = runtime.reset_gallery
    reader: FakeReader | RecoveringReader | None = None
    reader_fault = False
    tagged: Callable[[], str | None] | None = None
    if endpoint.role == "mystery":
        if feeder is not None:
            candidate = getattr(feeder, "tag", None)
            tagged = candidate if callable(candidate) else None
        if tagged is not None:
            reader = FakeReader()
        else:
            reader = RecoveringReader(section(cfg, "reader"))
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
    collector = evidence(cache.root, cfg, endpoint)
    records.evidence = collector
    collector.start()
    update_thread: Thread | None = None
    next_update = started
    update_root = cfg.get("update_root")

    def update() -> None:
        nonlocal next_update
        if fetcher_used is not None and isinstance(update_root, str):
            delay = request_software(
                Path(update_root), fetcher_used.base_url, fetcher_used.context,
            )
            next_update = time.monotonic_ns() // 1_000_000 + delay

    link.start()
    try:
        while not stop.is_set():
            now = time.monotonic_ns() // 1_000_000
            if (
                update_root and fetcher_used is not None and link.connected.is_set()
                and not endpoint.exhibit_open and now >= next_update
                and (update_thread is None or not update_thread.is_alive())
            ):
                next_update = now + RETRY_MS
                update_thread = Thread(target=update, name="object-update", daemon=True)
                update_thread.start()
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
                    trouble = fault(
                        audio=audio_fault or sound.failed,
                        sensor=sensing_fault(sensor_fault, sense, scan),
                        storage_free=free if free > 0 else -1,
                        reader=reader_fault,
                    )
                    if changes.new("fault", trouble):
                        record(
                            "health", "fault_changed", "ok" if trouble == "none" else "failed",
                            reason=trouble, disk_free_bytes=free, temp_mc=temperature_mc(),
                        )
                    endpoint.health(
                        now,
                        uptime_s=(now - started) // 1000,
                        disk_free_bytes=free,
                        memory_used_bytes=usage * (1 if sys.platform == "darwin" else 1024),
                        temp_mc=temperature_mc(),
                        fault=trouble,
                    )
                if endpoint.lease.connected and now >= next_lease:
                    next_lease = now + 1000
                    endpoint.request_lease(now)
                if endpoint.lease.connected:
                    endpoint.events.ready(now)
                path, data, retained = link.incoming.get(timeout=0.05)
                endpoint.receive(path, data, time.monotonic_ns() // 1_000_000, retained)
            except Empty:
                pass
            except (ValueError, ConnectionError) as error:
                record("messages", "exchange_failed", "failed", error=error, repeats=True)
            runtime.sense(sense.drain())
            if endpoint.lease.connected:
                runtime.apply(endpoint.settings)
            if worker is not None:
                worker.want(endpoint.manifest, endpoint.epochs.get("content_epoch"))
                endpoint.verified = list(worker.verified)
            if reader is not None:
                if tagged is not None and isinstance(reader, FakeReader):
                    reader.tag = tagged()
                tag = reader.poll()
                if isinstance(reader, RecoveringReader) and reader_fault != reader.fault:
                    reader_fault = reader.fault
                    next_health = 0
                now = time.monotonic_ns() // 1_000_000
                try:
                    endpoint.read_tag(tag, now)
                except (ValueError, ConnectionError) as error:
                    record("reader", "tag_not_sent", "failed", error=error, repeats=True)
                runtime.reader(tag, now)
            now = time.monotonic_ns() // 1_000_000
            try:
                endpoint.tick_check(now)
            except ConnectionError:
                endpoint.cancel_check()
            runtime.tick(now)
            if changes.new("connected", endpoint.lease.connected):
                record(
                    "messages",
                    "hub_connected" if endpoint.lease.connected else "hub_not_connected", "ok",
                )
            records.tick(
                now,
                endpoint.lease.connected and not endpoint.events.pending
                and endpoint.active_check is None,
            )
    finally:
        collector.stop()
        sense.stop()
        if worker is not None:
            worker.stop()
        if scan is not None:
            scan.stop()
        if reader is not None:
            reader.close()
        link.close()
        sound.close()


def selected_runtime(store: Generations) -> Path:
    while True:
        try:
            with store.maintenance():
                return store.path(store.recover()) / "runtime"
        except BlockingIOError:
            time.sleep(2)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", type=Path, required=True)
    args = parser.parse_args()
    capture_program_errors("node")
    config = read_config(args.config)
    if isinstance(update_root := config.get("update_root"), str):
        selected = selected_runtime(Generations(Path(update_root)))
        if Path(sys.prefix).resolve() != selected.resolve():
            launch = "/usr/lib/echotrace/launch"
            os.execv(launch, [launch, "node"])
    provisioning = section(config, "join")
    if provisioning:
        stop = Event()
        for name in (signal.SIGINT, signal.SIGTERM):
            signal.signal(name, lambda _signum, _frame: stop.set())
        if not join(named(config["node_id"]), provisioning, broker_config(config["broker"]), stop):
            return
    serve(config, args.config.parent)


if __name__ == "__main__":
    main()
