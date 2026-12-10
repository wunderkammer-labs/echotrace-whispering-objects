from dataclasses import asdict
from sqlite3 import Connection
from uuid import uuid4

from hub.services.event_sink import EventSink
from hub.services.exhibit import Exhibit
from hub.services.registry import Registry
from hub.services.time import Moment
from hub.services.visits import installation
from shared.mqtt_topics import Envelope, Scope, message

WALL0 = 1_780_000_000_000
HUB0 = 1_000
NODE0 = 100
EPOCHS = ("settings_epoch", "content_epoch", "gate_rev", "eligibility_epoch")


class Visit:
    def __init__(
        self,
        db: Connection,
        ids: dict[str, str],
        *,
        node: str = "n1",
        language: str = "fr",
        token: str = "token_a",
        joining: "Visit | None" = None,
    ) -> None:
        self.db = db
        self.ids = ids
        self.node = node
        self.node_boot = str(uuid4())
        self.sequences = {"control": 0, "health": 0, "events": 0}
        if joining is None:
            self.language = ids[language]
            self.hub_boot = str(uuid4())
            self.exhibit = Exhibit(db)
            if not installation(db)["is_open"]:
                self.exhibit.open(str(uuid4()), self.at(0))
            self.journey = self.exhibit.check_out(
                str(uuid4()), ids[token], self.language, self.at(0)
            )
            self.registry = Registry(db, self.hub_boot)
        else:
            self.language = joining.language
            self.hub_boot = joining.hub_boot
            self.exhibit = joining.exhibit
            self.journey = joining.journey
            self.registry = joining.registry
        self.sink = EventSink(db, self.registry)
        self.connection: dict[str, object] = {}
        self.connect(0)
        self.applied(0)
        assert self.lease(NODE0, 0) is not None

    def at(self, ms: int) -> Moment:
        return Moment(WALL0 + ms, HUB0 + ms, self.hub_boot, True)

    def next(self, stream: str) -> int:
        self.sequences[stream] += 1
        return self.sequences[stream]

    def connect(self, ms: int) -> Scope:
        self.nonce = str(uuid4())
        hello = message(
            self.node,
            self.node_boot,
            self.next("control"),
            "hello",
            None,
            {"nonce": self.nonce, "versions": [1], "clock_ms": NODE0 + ms, "release": "2.0.0"},
        )
        scope = self.registry.hello(hello, self.at(ms))
        self.connection = asdict(scope)
        return scope

    def epochs(self) -> dict[str, object]:
        state = installation(self.db)
        return {key: state[key] for key in EPOCHS}

    def applied(self, ms: int) -> None:
        update = message(
            self.node,
            self.node_boot,
            self.next("control"),
            "applied",
            self.connection,
            self.epochs(),
        )
        self.registry.update(update, self.at(ms))

    def health(self, node_ms: int, ms: int, **reported: object) -> None:
        body = {
            **self.epochs(),
            **reported,
            "clock_ms": node_ms,
            "uptime_s": 1,
            "disk_free_bytes": 1,
            "memory_used_bytes": 1,
            "temp_mc": None,
            "fault": "none",
        }
        report = message(
            self.node, self.node_boot, self.next("health"), "health", self.connection, body
        )
        self.registry.update(report, self.at(ms), health=True)

    def lease(self, node_ms: int, ms: int, *, admitting: bool = True) -> dict[str, object] | None:
        request = message(
            self.node,
            self.node_boot,
            1,
            "lease.request",
            self.connection,
            {**self.epochs(), "nonce": str(uuid4()), "sent_ms": node_ms},
        )
        return self.registry.lease(request, self.at(ms), admitting)

    def scope(self) -> dict[str, object]:
        generation = self.db.execute(
            "SELECT generation FROM active_visit WHERE journey_id=?", (self.journey,)
        ).fetchone()
        return {
            **self.connection,
            "journey": self.journey,
            "story": self.ids["story"],
            "generation": generation[0] if generation else 0,
            "gate_rev": installation(self.db)["gate_rev"],
        }

    def event(self, kind: str, node_ms: int, **body: object) -> Envelope:
        return message(
            self.node,
            self.node_boot,
            self.next("events"),
            kind,
            self.scope(),
            {**body, "occurrence_ms": node_ms},
        )

    def deliver(self, event: Envelope, ms: int, *, admitting: bool = True) -> str:
        return self.sink.accept(event, self.at(ms), admitting)

    def whisper(self, playback: str, node_ms: int, kind: str = "playback.started") -> Envelope:
        return self.event(
            kind,
            node_ms,
            object=self.ids["whisper"],
            playback=playback,
            language=self.language,
            version=self.ids[f"{self.tag()}_audio"],
        )

    def tag(self) -> str:
        return next(key for key in ("en", "fr") if self.ids[key] == self.language)
