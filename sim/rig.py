import argparse
import io
import json
import wave
from array import array
from dataclasses import dataclass, field
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import UUID, uuid4

from nodes.audio import RATE, Mixer, NullOutput
from nodes.beacons import Reading
from nodes.content import ContentCache, digest_of
from nodes.lease import LEASE_MS
from nodes.light import NullLight
from nodes.runtime import Runtime
from nodes.sense import Beacons, Sense
from nodes.sensing import Injected
from nodes.sound import Sound
from nodes.zones import ZoneSettings
from sim.trace import Line, load

LEASE_REQUEST_MS = 1000
WHISPER_AMPLITUDE = 1200
MURMUR_AMPLITUDE = 600
LINK_STATES = {"up", "down", "silent"}


def settings() -> dict[str, object]:
    return {"light": True}


@dataclass
class SimEndpoint:
    node: str
    object_id: str | None = str(UUID(int=11))
    story: str | None = str(UUID(int=12))
    epochs: dict[str, int] = field(default_factory=lambda: {"gate_rev": 1})
    visits: dict[str, dict[str, object]] = field(default_factory=dict)
    manifest: tuple[dict[str, object], ...] = ()
    settings: dict[str, object] | None = field(default_factory=settings)
    open: bool = False
    link: str = "up"
    deadline_ms: int = 0
    next_request_ms: int = 0
    events: list[tuple[int, str, str, str]] = field(default_factory=list)

    def advance(self, now_ms: int) -> None:
        if not self.open:
            self.deadline_ms = 0
        elif self.link == "up" and now_ms >= self.next_request_ms:
            self.deadline_ms = now_ms + LEASE_MS
            self.next_request_ms = now_ms + LEASE_REQUEST_MS

    def queue_event(
        self, kind: str, scope: dict[str, object], body: dict[str, object], now_ms: int
    ) -> None:
        if self.link == "down":
            raise ValueError("The node has not reconciled")
        self.events.append(
            (now_ms, kind, str(scope.get("journey", "")), str(body.get("language", "")))
        )

    def may_continue(self, journey: str, now_ms: int) -> bool:
        return now_ms < self.deadline_ms and any(
            row.get("journey") == journey for row in self.visits.values()
        )

    def may_start(self, journey: str, now_ms: int) -> bool:
        return self.link != "down" and self.may_continue(journey, now_ms)


class Rig:
    def __init__(self, workdir: Path, lines: list[Line]) -> None:
        self.workdir = workdir
        self.lines = lines
        self.exhibit_open = False
        self.end_ms: int | None = None
        self.levels: dict[str, dict[str, float]] = {}
        self.nodes: dict[str, SimEndpoint] = {}
        self.runtimes: dict[str, Runtime] = {}
        self.senses: dict[str, Sense] = {}
        self.clips: dict[str, tuple[str, str, str]] = {}
        self.languages = sorted(
            {line.values["lang"] for line in lines if line.kind in {"content", "checkout"}}
        )
        for language in self.languages:
            self.add_content(language, uuid4(), 4)

    def add_content(self, language: str, version: UUID, seconds: int) -> None:
        cache = ContentCache(self.workdir)
        whisper = wav_bytes(seconds)
        murmur = wav_bytes(seconds, MURMUR_AMPLITUDE)
        for data in (whisper, murmur):
            cache.store(digest_of(data), data)
        self.clips[language] = (str(version), digest_of(whisper), digest_of(murmur))
        for endpoint in self.nodes.values():
            self.refresh(endpoint)

    def refresh(self, endpoint: SimEndpoint) -> None:
        rows: list[dict[str, object]] = [
            {
                "id": version,
                "language_id": language,
                "purpose": "whisper",
                "audio_digest": whisper,
                "murmur_digest": murmur,
            }
            for language, (version, whisper, murmur) in self.clips.items()
        ]
        endpoint.manifest = tuple(rows)

    def readings(self, name: str) -> Beacons:
        def current(_now_ms: int) -> list[Reading]:
            return [Reading(token, rssi) for token, rssi in self.levels.get(name, {}).items()]

        return current

    def node(self, name: str) -> Runtime:
        if name not in self.runtimes:
            endpoint = SimEndpoint(name, open=self.exhibit_open)
            self.senses[name] = Sense(Injected(), self.readings(name))
            runtime = Runtime(
                endpoint,
                ZoneSettings(),
                Sound(Mixer(NullOutput()), NullLight()),
                ContentCache(self.workdir),
            )
            self.nodes[name] = endpoint
            self.runtimes[name] = runtime
            self.refresh(endpoint)
        return self.runtimes[name]

    def apply(self, line: Line) -> None:
        if line.source == "global":
            if line.kind == "open":
                self.exhibit_open = line.values["exhibit"] == "1"
                for endpoint in self.nodes.values():
                    endpoint.open = self.exhibit_open
            elif line.kind == "end":
                self.end_ms = int(line.values["ms"])
            return
        if line.source == "hub":
            return
        self.node(line.source)
        endpoint = self.nodes[line.source]
        if line.kind == "open":
            endpoint.open = line.values["exhibit"] == "1"
        elif line.kind == "end":
            self.end_ms = int(line.values["ms"])
        elif line.kind == "distance":
            source = self.senses[line.source].source
            assert isinstance(source, Injected)
            source.set(int(line.values["mm"]))
        elif line.kind == "beacon" and line.subject is not None:
            levels = self.levels.setdefault(line.source, {})
            if line.values.get("seen") == "0":
                levels.pop(line.subject, None)
            else:
                levels[line.subject] = float(line.values["rssi"])
        elif line.kind == "checkout" and line.subject is not None:
            endpoint.visits[line.subject] = {
                "beacon": line.subject,
                "journey": line.values["journey"],
                "generation": int(line.values["generation"]),
                "language": line.values["lang"],
            }
        elif line.kind == "language" and line.subject is not None:
            row = endpoint.visits.get(line.subject)
            if row is not None:
                row["language"] = line.values["lang"]
        elif line.kind == "content":
            language = line.subject or line.values["lang"]
            version = UUID(line.values["version"])
            self.add_content(language, version, int(line.values["seconds"]))
        elif line.kind == "link":
            if line.values["state"] not in LINK_STATES:
                raise ValueError(f"Unknown link state {line.values['state']}")
            endpoint.link = line.values["state"]
            if endpoint.link == "up":
                endpoint.next_request_ms = 0

    def run(self) -> list[str]:
        outcomes: list[str] = []
        self.sound: list[str] = []
        self.audible: dict[str, bool] = {}
        now = 0
        for line in self.lines:
            while now <= line.at_ms:
                self.tick(now)
                now += 50
            self.apply(line)
        if self.end_ms is None:
            self.end_ms = (self.lines[-1].at_ms if self.lines else 0) + 15_000
        while now <= self.end_ms:
            self.tick(now)
            now += 50
        for name, endpoint in self.nodes.items():
            for at_ms, kind, journey, language in endpoint.events:
                if kind in {"playback.started", "playback.late_arrival", "whisper.heard"}:
                    outcomes.append(
                        f"{at_ms} {name} {kind} journey={journey} language={language}"
                    )
        outcomes.extend(self.sound)
        return sorted(outcomes, key=lambda text: int(text.split()[0]))

    def tick(self, now: int) -> None:
        for name, runtime in self.runtimes.items():
            self.nodes[name].advance(now)
            sense = self.senses[name]
            sense.step(now)
            runtime.sense(sense.drain())
            runtime.tick(now)
            runtime.sound.step(now)
            audible = not runtime.sound.silent
            if audible != self.audible.get(name, False):
                self.audible[name] = audible
                self.sound.append(f"{now} {name} audio.{'on' if audible else 'silent'}")


def wav_bytes(seconds: int, amplitude: int = WHISPER_AMPLITUDE) -> bytes:
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as out:
        out.setnchannels(1)
        out.setsampwidth(2)
        out.setframerate(RATE)
        out.writeframes(array("h", [amplitude] * (RATE * seconds)).tobytes())
    return buffer.getvalue()


def run(path: Path, workdir: Path) -> list[str]:
    return Rig(workdir, load(path)).run()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--trace", type=Path, required=True)
    parser.add_argument("--workdir", type=Path)
    args = parser.parse_args()
    if args.workdir is None:
        with TemporaryDirectory() as directory:
            outcomes = run(args.trace, Path(directory))
    else:
        outcomes = run(args.trace, args.workdir)
    for line in outcomes:
        print(line)
    print(json.dumps({"outcomes": len(outcomes)}))


if __name__ == "__main__":
    main()
