import asyncio
import logging
import sqlite3
import time
from collections import OrderedDict, deque
from dataclasses import replace
from threading import Event, Lock, Thread

from hub.db.store import mutation
from hub.services.sightings import HubRadio, Sighting, record
from hub.services.time import Moment
from hub.services.tokens import Tokens
from nodes.beacons import EDDYSTONE_SERVICE, identify, parse_eddystone_tlm

LOG = logging.getLogger(__name__)
QUEUE_LIMIT = 1024
DEVICE_LIMIT = 1024
RETRY_SECONDS = 30


def monotonic_ms() -> int:
    return time.monotonic_ns() // 1_000_000


class BeaconListener:
    def __init__(self) -> None:
        self.queue: deque[Sighting] = deque(maxlen=QUEUE_LIMIT)
        self.batteries: OrderedDict[str, int] = OrderedDict()
        self.lock = Lock()
        self.stop_event = Event()
        self.thread: Thread | None = None
        self.failure: str | None = None

    def start(self) -> None:
        self.thread = Thread(target=self._run, name="hub-beacons", daemon=True)
        self.thread.start()

    def stop(self) -> None:
        self.stop_event.set()
        if self.thread is not None:
            self.thread.join(timeout=5)

    def drain(self) -> list[Sighting]:
        with self.lock:
            drained = list(self.queue)
            self.queue.clear()
        return drained

    def _remember_battery(self, address: str, millivolts: int) -> None:
        self.batteries.pop(address, None)
        self.batteries[address] = millivolts
        while len(self.batteries) > DEVICE_LIMIT:
            self.batteries.popitem(last=False)

    def accept(
        self,
        address: str,
        manufacturer: dict[int, bytes],
        service: dict[str, bytes],
        rssi: int | None,
        mono_ms: int,
    ) -> None:
        with self.lock:
            telemetry = service.get(EDDYSTONE_SERVICE)
            if telemetry is not None:
                reading = parse_eddystone_tlm(telemetry)
                if reading is not None and reading["battery_mv"]:
                    self._remember_battery(address, reading["battery_mv"])
            beacon = identify(manufacturer, service)
            if beacon is None or rssi is None or not -127 <= rssi <= 20:
                return
            self.queue.append(Sighting(beacon, int(rssi), mono_ms, self.batteries.get(address)))

    def _run(self) -> None:
        while not self.stop_event.is_set():
            try:
                asyncio.run(self._scan())
            except Exception as error:
                failure = f"{type(error).__name__}: {error}"
                if failure != self.failure:
                    LOG.warning(
                        "The hub can’t listen for token beacons: %s", failure, exc_info=error,
                    )
                self.failure = failure
                self.stop_event.wait(RETRY_SECONDS)

    async def _scan(self) -> None:
        from bleak import BleakScanner  # type: ignore[import-not-found]

        def detected(device: object, advertisement: object) -> None:
            self.accept(
                str(getattr(device, "address", "")),
                dict(getattr(advertisement, "manufacturer_data", {}) or {}),
                dict(getattr(advertisement, "service_data", {}) or {}),
                getattr(advertisement, "rssi", None),
                monotonic_ms(),
            )

        async with BleakScanner(detection_callback=detected):
            self.failure = None
            while not self.stop_event.is_set():
                await asyncio.sleep(0.25)


SIGHTING_KEEP_MS = 10 * 60_000


def take_in(db: sqlite3.Connection, heard: list[Sighting], now: Moment) -> None:
    radio = HubRadio()
    for sighting in heard:
        radio.observe(sighting)
    with mutation(db):
        Tokens(db).absorb(radio, now)
        paired = {row[0] for row in db.execute("SELECT beacon_id FROM token_pairing")}
        for sighting in radio.known.values():
            if sighting.beacon in paired:
                continue
            seen = replace(
                now, wall_ms=now.wall_ms - (now.mono_ms - sighting.mono_ms),
                mono_ms=sighting.mono_ms,
            )
            record(db, sighting.beacon, sighting.rssi, sighting.battery_mv, seen)
        db.execute(
            "DELETE FROM beacon_sighting WHERE seen_wall_ms<?",
            (now.wall_ms - SIGHTING_KEEP_MS,),
        )
