from dataclasses import dataclass, field
from pathlib import Path

KINDS = {"open", "end", "distance", "beacon", "checkout", "language", "content", "link"}
REQUIRED = {
    "open": {"exhibit"},
    "end": {"ms"},
    "distance": {"mm"},
    "beacon": {"rssi"},
    "checkout": {"journey", "generation", "lang"},
    "language": {"lang"},
    "content": {"lang", "seconds", "version"},
    "link": {"state"},
}


@dataclass(frozen=True)
class Line:
    at_ms: int
    source: str
    kind: str
    values: dict[str, str] = field(default_factory=dict)
    subject: str | None = None


def load(path: Path) -> list[Line]:
    lines: list[Line] = []
    previous = -1
    for number, raw in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        text = raw.strip()
        if not text or text.startswith("#"):
            continue
        parts = text.split()
        if len(parts) < 3:
            raise ValueError(f"{path}:{number}: expected at_ms source kind")
        try:
            at_ms = int(parts[0])
        except ValueError as error:
            raise ValueError(f"{path}:{number}: invalid time") from error
        if at_ms < previous:
            raise ValueError(f"{path}:{number}: trace is out of time order")
        previous = at_ms
        source, kind = parts[1], parts[2]
        if kind not in KINDS:
            raise ValueError(f"{path}:{number}: unknown kind {kind}")
        if source != "global" and source != "hub" and not source.startswith("node-"):
            raise ValueError(f"{path}:{number}: unknown source {source}")
        subject = None
        rest = parts[3:]
        if rest and "=" not in rest[0]:
            subject = rest[0]
            rest = rest[1:]
        values: dict[str, str] = {}
        for pair in rest:
            if "=" not in pair:
                raise ValueError(f"{path}:{number}: expected key=value")
            key, value = pair.split("=", 1)
            if key in values:
                raise ValueError(f"{path}:{number}: repeated {key}")
            values[key] = value
        if kind == "beacon" and "seen" in values:
            values.setdefault("rssi", "-200")
        missing = REQUIRED[kind] - set(values)
        if missing:
            raise ValueError(f"{path}:{number}: missing {sorted(missing)}")
        lines.append(Line(at_ms, source, kind, values, subject))
    return lines


def named_cases(root: Path) -> dict[str, Path]:
    return {path.stem: path for path in sorted(root.glob("*.trace"))}
