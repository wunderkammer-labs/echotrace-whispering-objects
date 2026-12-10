import argparse
from pathlib import Path

from nodes.main import serve
from nodes.runtime import Runtime
from nodes.sensing import Injected
from shared.mqtt_topics import fields, named
from shared.runtime_config import read_config
from sim.trace import Line, load


class Replay:
    def __init__(self, path: Path, node: str) -> None:
        self.lines: list[Line] = [line for line in load(path) if line.source == node]
        self.levels: dict[str, float] = {}
        self.index = 0

    def __call__(
        self, elapsed_ms: int, now_ms: int, runtime: Runtime, injected: Injected
    ) -> None:
        while self.index < len(self.lines) and self.lines[self.index].at_ms <= elapsed_ms:
            line = self.lines[self.index]
            self.index += 1
            if line.kind == "distance":
                injected.set(int(line.values["mm"]))
            elif line.kind == "beacon" and line.subject is not None:
                if line.values.get("seen") == "0":
                    self.levels.pop(line.subject, None)
                else:
                    self.levels[line.subject] = float(line.values["rssi"])
        for token, level in self.levels.items():
            runtime.beacon(token, level, now_ms)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", type=Path, required=True)
    args = parser.parse_args()
    cfg = read_config(args.config)
    replay = fields(cfg["replay"])
    node = named(replay.get("node"))
    trace = Path(named(replay.get("trace"), maximum=4096))
    serve(cfg, args.config.parent, Replay(trace, node))


if __name__ == "__main__":
    main()
