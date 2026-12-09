import argparse
import json
import math
import sys
from collections.abc import Mapping
from typing import TextIO

from sim.clock import FakeClock
from sim.radio import BeaconRadio

ROLES = ("whisper", "mystery", "combined")


class SimNode:
    def __init__(self, role: str) -> None:
        if role not in ROLES:
            raise ValueError("Unknown simulator role")
        self.role = role
        self.clock = FakeClock()
        self.radio = BeaconRadio()
        self.distance_mm: float | None = None
        self.tag: str | None = None

    def inject(self, sample: Mapping[str, object]) -> dict[str, object]:
        kind = sample.get("kind")
        event: dict[str, object] = {"kind": kind, "role": self.role}
        if kind == "advance":
            self.clock.advance(number(sample.get("seconds"), "seconds"))
        elif kind == "distance":
            distance = number(sample.get("mm"), "mm")
            if distance < 0:
                raise ValueError("Distance must be non-negative")
            self.distance_mm = distance
            event["mm"] = distance
        elif kind == "beacon":
            beacon, rssi = sample.get("beacon"), sample.get("rssi")
            if not isinstance(beacon, str) or not beacon:
                raise ValueError("beacon must be a non-empty string")
            if not isinstance(rssi, int) or isinstance(rssi, bool):
                raise ValueError("rssi must be an integer")
            self.radio.transmit(beacon, rssi)
            event.update(beacon=beacon, rssi=rssi)
        elif kind == "placement":
            tag = sample.get("tag")
            if "tag" not in sample or (tag is not None and (not isinstance(tag, str) or not tag)):
                raise ValueError("tag must be a non-empty string or null")
            self.tag = tag
            event["tag"] = tag
        else:
            raise ValueError("Expected advance, distance, beacon or placement")
        event["at"] = self.clock.monotonic
        return event


def number(value: object, field: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{field} must be a finite number")
    try:
        if math.isfinite(value):
            return float(value)
    except OverflowError:
        pass
    raise ValueError(f"{field} must be a finite number")


def run(node: SimNode, input_stream: TextIO, output_stream: TextIO) -> None:
    for line in input_stream:
        try:
            sample = json.loads(line)
            if not isinstance(sample, dict):
                raise ValueError("Expected one JSON object per line")
            result = node.inject(sample)
        except ValueError as exc:
            result = {"error": str(exc)}
        print(json.dumps(result), file=output_stream, flush=True)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--role", choices=ROLES, required=True)
    args = parser.parse_args()
    run(SimNode(args.role), sys.stdin, sys.stdout)


if __name__ == "__main__":
    main()
