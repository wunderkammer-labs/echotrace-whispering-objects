from dataclasses import dataclass
from uuid import uuid4

from shared.mqtt_topics import LEASE_MS, REFUSED_MS, Scope, identifier, integer


@dataclass(frozen=True)
class Challenge:
    nonce: str
    sent_ms: int
    gate_rev: int
    eligibility_epoch: int
    check_id: str | None


class PlaybackLease:
    def __init__(self) -> None:
        self.scope: Scope | None = None
        self.gate_rev = -1
        self.eligibility_epoch = -1
        self.challenge: Challenge | None = None
        self.deadline_ms = 0
        self.connected = False
        self.check_id: str | None = None
        self.granted_eligibility = -1

    def sync(self, scope: Scope, gate_rev: int, eligibility_epoch: int) -> None:
        if self.scope != scope or gate_rev != self.gate_rev:
            self.deadline_ms = 0
        if self.scope != scope or (gate_rev, eligibility_epoch) != (
            self.gate_rev,
            self.eligibility_epoch,
        ):
            self.challenge = None
        self.scope = scope
        self.gate_rev = gate_rev
        self.eligibility_epoch = eligibility_epoch
        self.connected = True

    def request(self, now_ms: int, check_id: str | None = None) -> dict[str, object]:
        if not self.connected or self.scope is None:
            raise ValueError("Synchronise the node before requesting playback")
        self.challenge = Challenge(
            str(uuid4()), now_ms, self.gate_rev, self.eligibility_epoch, check_id
        )
        body: dict[str, object] = {
            "nonce": self.challenge.nonce,
            "gate_rev": self.gate_rev,
            "eligibility_epoch": self.eligibility_epoch,
            "sent_ms": now_ms,
        }
        if check_id is not None:
            body["check_id"] = check_id
        return body

    def accept(self, scope: Scope, reply: dict[str, object], now_ms: int) -> bool:
        pending = self.challenge
        if not self.connected or pending is None or scope != self.scope:
            return False
        if identifier(reply.get("nonce")) != pending.nonce:
            return False
        self.challenge = None
        if reply.get("valid_ms") == REFUSED_MS:
            return False
        if (
            reply.get("gate_rev") != pending.gate_rev
            or reply.get("eligibility_epoch") != (pending.eligibility_epoch)
            or reply.get("check_id") != pending.check_id
        ):
            return False
        deadline = pending.sent_ms + integer(reply.get("valid_ms"), minimum=1, maximum=LEASE_MS)
        if deadline <= now_ms:
            return False
        self.deadline_ms = deadline
        self.check_id = pending.check_id
        self.granted_eligibility = pending.eligibility_epoch
        return True

    def revoke(self, gate_rev: int, eligibility_epoch: int) -> None:
        if gate_rev >= self.gate_rev and eligibility_epoch >= self.eligibility_epoch:
            self.gate_rev = gate_rev
            self.eligibility_epoch = eligibility_epoch
            self.deadline_ms = 0
            self.challenge = None

    def disconnect(self) -> None:
        self.connected = False
        self.challenge = None

    def can_start(self, now_ms: int, check_id: str | None = None) -> bool:
        return (
            self.connected
            and now_ms < self.deadline_ms
            and check_id == self.check_id
            and self.granted_eligibility == self.eligibility_epoch
        )

    def may_continue(self, now_ms: int) -> bool:
        return now_ms < self.deadline_ms
