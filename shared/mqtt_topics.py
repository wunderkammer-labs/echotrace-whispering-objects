import json
import re
from dataclasses import asdict, dataclass
from uuid import UUID, uuid4

MAX_PAYLOAD = 65536
LEASE_MS = 5_000
REFUSED_MS = 0
VERSIONS = (1,)
NODE_CHANNELS = frozenset(
    {"hello", "applied", "health", "lease/request", "test/result", "events", "pairing/result",
     "diagnostics"}
)
HUB_CHANNELS = frozenset(
    {
        "sync",
        "lease/reply",
        "command/revoke",
        "command/test",
        "command/placement",
        "events/ack",
        "pairing/request",
        "diagnostics/ack",
    }
)
NODE_ID = re.compile(r"[a-z0-9][a-z0-9-]{0,47}")
RESERVED_IDS = frozenset({"hub"})
ROLES = frozenset({"whisper", "mystery"})
PLACEMENT_KINDS = frozenset({"prompt", "conclusion"})
STREAMS = {
    "hello": "control",
    "applied": "control",
    "test/result": "control",
    "pairing/result": "control",
    "sync": "control",
    "command/revoke": "control",
    "command/test": "control",
    "command/placement": "control",
    "pairing/request": "control",
    "health": "health",
    "lease/request": "lease",
    "lease/reply": "lease",
    "events": "events",
    "events/ack": "events",
    "diagnostics": "diagnostics",
    "diagnostics/ack": "diagnostics",
}


def identifier(value: object) -> str:
    if isinstance(value, str):
        try:
            if str(UUID(value)) == value:
                return value
        except ValueError:
            pass
    raise ValueError("Expected a canonical UUID")


def named(value: object, *, maximum: int = 128) -> str:
    if not isinstance(value, str) or not value or len(value) > maximum:
        raise ValueError("Invalid name")
    return value


def integer(value: object, *, minimum: int = 0, maximum: int = 2**63 - 1) -> int:
    if type(value) is not int or not minimum <= value <= maximum:
        raise ValueError("Invalid integer")
    return value


def fields(value: object) -> dict[str, object]:
    if not isinstance(value, dict) or any(not isinstance(key, str) for key in value):
        raise ValueError("Expected a JSON object")
    return dict(value)


def stream(channel: str) -> str:
    return STREAMS[channel]


def topic(node: str, channel: str) -> str:
    if (
        not NODE_ID.fullmatch(node)
        or node in RESERVED_IDS
        or channel not in NODE_CHANNELS | HUB_CHANNELS
    ):
        raise ValueError("Unknown MQTT topic")
    return f"node/{node}/{channel}"


def parse_topic(value: str) -> tuple[str, str]:
    prefix, node, channel = value.split("/", 2)
    if prefix != "node" or value != topic(node, channel):
        raise ValueError("Unknown MQTT topic")
    return node, channel


def node_acl(node: str, reader: bool = False) -> list[str]:
    incoming = HUB_CHANNELS if reader else HUB_CHANNELS - {"pairing/request", "command/placement"}
    outgoing = NODE_CHANNELS if reader else NODE_CHANNELS - {"pairing/result"}
    return [
        *(f"topic read {topic(node, channel)}" for channel in sorted(incoming)),
        *(f"topic write {topic(node, channel)}" for channel in sorted(outgoing)),
    ]


def unique_object(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("Repeated JSON member")
    return result


@dataclass(frozen=True)
class Scope:
    recovery: str
    connection: str
    hub_boot: str

    @classmethod
    def parse(cls, data: dict[str, object]) -> "Scope":
        return cls(*(identifier(data.get(key)) for key in ("recovery", "connection", "hub_boot")))


@dataclass(frozen=True)
class Envelope:
    v: int
    kind: str
    id: str
    producer: str
    boot: str
    seq: int
    scope: dict[str, object] | None
    body: dict[str, object]

    def encode(self) -> bytes:
        data = json.dumps(asdict(self), allow_nan=False, separators=(",", ":")).encode("utf-8")
        if len(data) > MAX_PAYLOAD:
            raise ValueError("MQTT message exceeds its size cap")
        return data

    @classmethod
    def decode(cls, data: bytes) -> "Envelope":
        if len(data) > MAX_PAYLOAD:
            raise ValueError("MQTT message exceeds its size cap")
        try:
            obj = fields(json.loads(data.decode("utf-8"), object_pairs_hook=unique_object))
        except RecursionError as exc:
            raise ValueError("MQTT message nesting is too deep") from exc
        if set(obj) != {"v", "kind", "id", "producer", "boot", "seq", "scope", "body"}:
            raise ValueError("Unexpected envelope members")
        return cls(
            integer(obj["v"], minimum=1),
            named(obj["kind"]),
            identifier(obj["id"]),
            named(obj["producer"]),
            identifier(obj["boot"]),
            integer(obj["seq"], minimum=1),
            None if obj["scope"] is None else fields(obj["scope"]),
            fields(obj["body"]),
        )


def message(
    producer: str,
    boot: str,
    sequence: int,
    kind: str,
    scope: dict[str, object] | None,
    body: dict[str, object],
) -> Envelope:
    return Envelope(1, kind, str(uuid4()), producer, boot, sequence, scope, body)


def negotiate(options: object) -> int:
    if not isinstance(options, list):
        raise ValueError("Expected a list of protocol versions")
    offered = {integer(option, minimum=1) for option in options}
    selected = offered.intersection(VERSIONS)
    if not selected:
        raise ValueError("Unsupported node protocol")
    return max(selected)
