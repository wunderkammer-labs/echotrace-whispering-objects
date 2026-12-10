from collections.abc import Callable
from secrets import token_hex

from hub.db.store import mutation
from hub.services.activity import log_activity
from hub.services.clock_state import mark_confirmed
from hub.services.exhibit import Exhibit
from hub.services.time import Moment
from shared.mqtt_topics import fields, integer

CLOCK_REQUEST_MS = 30_000
MIN_UTC_MS = 946_684_800_000
MAX_UTC_MS = 4_102_444_800_000


class ClockRecovery:
    def __init__(
        self,
        exhibit: Exhibit,
        set_wall: Callable[[int], None],
        repair_certificates: Callable[[], bool],
        certificates_valid: Callable[[], bool],
    ) -> None:
        self.exhibit = exhibit
        self.set_wall = set_wall
        self.repair_certificates = repair_certificates
        self.certificates_valid = certificates_valid
        self.challenge: str | None = None
        self.deadline_ms = 0

    def initiate(self, now: Moment) -> dict[str, object]:
        self.challenge = token_hex(24)
        self.deadline_ms = now.mono_ms + CLOCK_REQUEST_MS
        return {"nonce": self.challenge, "expires_in_ms": CLOCK_REQUEST_MS}

    def handle(self, incoming: object, now: Moment) -> dict[str, object]:
        request = fields(incoming)
        nonce = self.challenge
        if nonce is None or request.get("nonce") != nonce or now.mono_ms >= self.deadline_ms:
            raise ValueError("Recovery request expired or already used")
        self.challenge = None
        action = request.get("action")
        if action == "status" and set(request) == {"nonce", "action"}:
            return {"clock_ms": now.wall_ms, "pause": self.exhibit.clock_recovery}
        if action == "set_time" and set(request) == {"nonce", "action", "utc_ms"}:
            if not self.exhibit.can_set_clock():
                raise ValueError("Close the exhibit before setting the time")
            value = integer(request["utc_ms"], minimum=MIN_UTC_MS, maximum=MAX_UTC_MS)
            self.set_wall(value)
            valid = self.certificates_valid()
            if valid:
                self.exhibit.confirm_clock(True, value)
            else:
                with mutation(self.exhibit.db):
                    mark_confirmed(self.exhibit.db, value)
            self.log(value, "clock_recovered", {"from_ms": now.wall_ms, "to_ms": value})
            return {"verified": valid}
        if action == "renew_certificates" and set(request) == {"nonce", "action"}:
            if not self.repair_certificates() or not self.certificates_valid():
                raise ValueError("Certificates could not be repaired")
            if self.exhibit.clock_recovery:
                self.exhibit.confirm_clock(True, now.wall_ms)
            self.log(now.wall_ms, "certificates_repaired", {})
            return {"verified": True}
        raise ValueError("Unsupported recovery action")

    def log(self, wall_ms: int, kind: str, details: dict[str, object]) -> None:
        with mutation(self.exhibit.db):
            log_activity(self.exhibit.db, wall_ms, kind, details)
