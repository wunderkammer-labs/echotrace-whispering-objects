import asyncio
from collections import deque
from threading import Event, Thread

from nodes.beacons import Reading, readings
from shared.incidents import record

QUEUE_LIMIT = 256


class BleScan:
    def __init__(self) -> None:
        self.queue: deque[Reading] = deque(maxlen=QUEUE_LIMIT)
        self.stop_event = Event()
        self.thread: Thread | None = None
        self.failure: str | None = None

    def start(self) -> None:
        self.thread = Thread(target=self._run, name="ble-scan", daemon=True)
        self.thread.start()

    def stop(self) -> None:
        self.stop_event.set()
        if self.thread is not None:
            self.thread.join(timeout=5)

    def drain(self) -> list[Reading]:
        drained = list(self.queue)
        self.queue.clear()
        return drained

    def accept(
        self, manufacturer: dict[int, bytes], service: dict[str, bytes], rssi: int | None
    ) -> None:
        for reading in readings(manufacturer, service, rssi):
            self.queue.append(reading)

    def _run(self) -> None:
        try:
            asyncio.run(self._scan())
        except Exception as error:
            self.failure = f"{type(error).__name__}: {error}"
            record("bluetooth", "scan_failed", "failed", error=error)

    async def _scan(self) -> None:
        from bleak import BleakScanner  # type: ignore[import-not-found]

        def detected(_device: object, advertisement: object) -> None:
            manufacturer = getattr(advertisement, "manufacturer_data", {})
            service = getattr(advertisement, "service_data", {})
            rssi = getattr(advertisement, "rssi", None)
            self.accept(manufacturer, service, rssi)

        async with BleakScanner(detection_callback=detected):
            while not self.stop_event.is_set():
                await asyncio.sleep(0.25)
