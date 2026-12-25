from collections import deque
from collections.abc import Callable
from dataclasses import dataclass
from random import randint

from shared.incidents import record
from shared.mqtt_topics import Envelope, identifier

RETRY_WINDOW_MS = 30_000


def note(event: str, outcome: str, reason: str, frame: Envelope) -> None:
    record(
        "events", event, outcome, reason=reason, repeats=True, event_id=frame.id,
        kind=frame.kind,
        attempt=str(frame.body.get("attempt") or frame.body.get("placement") or ""),
        playback=frame.body.get("playback"), journey=(frame.scope or {}).get("journey"),
    )


@dataclass
class Pending:
    frame: Envelope
    created_ms: int
    next_send_ms: int
    backoff_ms: int = 100


class Events:
    def __init__(self, publish: Callable[[bytes], None]) -> None:
        self.publish = publish
        self.pending: deque[Pending] = deque()

    def add(self, frame: Envelope, now_ms: int) -> None:
        if len(self.pending) >= 128:
            note("event_dropped", "lost", "queue_full", frame)
            raise ValueError("Node event queue is full")
        self.pending.append(Pending(frame, now_ms, now_ms))

    def ready(self, now_ms: int) -> None:
        while self.pending and self.pending[0].created_ms + RETRY_WINDOW_MS <= now_ms:
            note("event_expired", "lost", "no_answer", self.pending.popleft().frame)
        if not self.pending or self.pending[0].next_send_ms > now_ms:
            return
        item = self.pending[0]
        self.publish(item.frame.encode())
        item.next_send_ms = now_ms + item.backoff_ms + randint(0, item.backoff_ms // 4)
        item.backoff_ms = min(2000, item.backoff_ms * 2)

    def acknowledge(self, body: dict[str, object]) -> bool:
        event_id = identifier(body.get("event_id"))
        if not self.pending or self.pending[0].frame.id != event_id:
            return False
        status = body.get("status")
        if status not in {"accepted", "duplicate", "rejected"}:
            note("event_answer", "retry", "hub_busy", self.pending[0].frame)
            return False
        frame = self.pending.popleft().frame
        if status == "rejected":
            note("event_answer", "refused", str(body.get("reason", "")), frame)
        return True
