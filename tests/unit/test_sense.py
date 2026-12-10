import time

from nodes.beacons import Reading
from nodes.sense import BEACON_MS, DISTANCE_MS, QUEUE_LIMIT, Sense
from nodes.sensing import Injected


class Broken:
    def read_mm(self) -> int | None:
        raise OSError("i2c bus error")

    def close(self) -> None:
        pass


def test_distance_is_read_twenty_times_a_second() -> None:
    source = Injected()
    source.set(640)
    sense = Sense(source)
    for now in range(0, 1000, 10):
        sense.step(now)
    distances = [sample for sample in sense.drain() if sample.token is None]
    assert len(distances) == 1000 // DISTANCE_MS
    assert {sample.value for sample in distances} == {640.0}


def test_each_beacon_is_sampled_four_times_a_second_as_its_average() -> None:
    levels = iter([-60.0, -70.0] * 1000)

    def beacons(_now_ms: int) -> list[Reading]:
        return [Reading("t1", next(levels))]

    sense = Sense(Injected(), beacons)
    for now in range(0, 1001, 50):
        sense.step(now)
    samples = [sample for sample in sense.drain() if sample.token == "t1"]
    assert [sample.at_ms for sample in samples] == list(range(0, 1001, BEACON_MS))
    assert [sample.value for sample in samples[1:]] == [-66.0, -64.0, -66.0, -64.0]


def test_under_pressure_the_oldest_samples_drop() -> None:
    sense = Sense(Injected())
    for now in range(0, (QUEUE_LIMIT + 10) * DISTANCE_MS, DISTANCE_MS):
        sense.step(now)
    samples = sense.drain()
    assert len(samples) == QUEUE_LIMIT
    assert samples[0].at_ms == 10 * DISTANCE_MS


def test_a_failing_sensor_reads_far_and_is_reported() -> None:
    sense = Sense(Broken())
    sense.step(0)
    assert sense.failed is True
    assert sense.drain()[0].value == 5000.0


def test_the_thread_samples_until_it_is_stopped() -> None:
    source = Injected()
    source.set(500)
    sense = Sense(source)
    sense.start()
    deadline = time.monotonic() + 2
    while not sense.queue and time.monotonic() < deadline:
        time.sleep(0.01)
    sense.stop()
    assert sense.thread is not None and not sense.thread.is_alive()
    assert sense.drain()
