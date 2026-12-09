import math


class FakeClock:
    wall_time: float

    def __init__(self, wall_time: float = 0) -> None:
        self.monotonic = 0.0
        self.set_wall_time(wall_time)

    def advance(self, seconds: float) -> None:
        if not math.isfinite(seconds) or seconds < 0:
            raise ValueError("Elapsed time must be finite and non-negative")
        elapsed = self.monotonic + seconds
        timestamp = self.wall_time + seconds
        if not math.isfinite(elapsed) or not math.isfinite(timestamp):
            raise ValueError("Clock advance exceeds the finite range")
        self.monotonic, self.wall_time = elapsed, timestamp

    def set_wall_time(self, timestamp: float) -> None:
        if not math.isfinite(timestamp):
            raise ValueError("Wall time must be finite")
        self.wall_time = timestamp
