import asyncio
import sys
import types

import pytest

from nodes.ble import BleScan


def test_the_queue_is_bounded_and_drains() -> None:
    scan = BleScan()
    for index in range(300):
        scan.queue.append(type("R", (), {"token": str(index), "rssi": -60.0})())
    drained = scan.drain()
    assert len(drained) == 256
    assert scan.drain() == []


def test_a_known_advertisement_becomes_a_reading() -> None:
    scan = BleScan()
    uid = bytes.fromhex("00112233445566778899aabbccddeeff")
    data = b"\x02\x15" + uid + b"\x00\x01" + b"\x00\x02" + b"\xc5"
    scan.accept({0x004C: data}, {}, -61)
    assert [reading.rssi for reading in scan.drain()] == [-61.0]


def test_the_scan_loop_uses_bleak_and_stops(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[str] = []

    class FakeScanner:
        def __init__(self, detection_callback: object) -> None:
            self.callback = detection_callback
            calls.append("init")

        async def __aenter__(self) -> "FakeScanner":
            calls.append("enter")
            return self

        async def __aexit__(self, *exc: object) -> None:
            calls.append("exit")

    module = types.SimpleNamespace(BleakScanner=FakeScanner)
    monkeypatch.setitem(sys.modules, "bleak", module)
    scan = BleScan()

    async def drive() -> None:
        task = asyncio.create_task(scan._scan())
        await asyncio.sleep(0.6)
        scan.stop_event.set()
        await asyncio.wait_for(task, timeout=2)

    asyncio.run(drive())
    assert calls == ["init", "enter", "exit"]
