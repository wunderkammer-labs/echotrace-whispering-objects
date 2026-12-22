import sqlite3
from dataclasses import dataclass


@dataclass(frozen=True)
class FaultWords:
    problem: str
    check: str
    label: str


WHISPER_FAULTS = {
    "audio": FaultWords(
        "can’t play sound",
        "Check the amplifier and speaker wires against step 6 of the install guide.",
        "Can’t play sound",
    ),
    "sensor": FaultWords(
        "can’t sense visitors",
        "Check the four distance sensor wires against step 6 of the install guide.",
        "Can’t sense visitors",
    ),
}
MYSTERY_FAULTS = {
    "audio": FaultWords(
        "can’t play sound",
        "Check that the USB audio adapter and earbuds are plugged in.",
        "Can’t play sound",
    ),
    "reader": FaultWords(
        "can’t read tokens",
        "Check that the token reader is pressed onto the pins and its switches are set to I2C.",
        "Can’t read tokens",
    ),
}
SHARED_FAULTS = {
    "storage": FaultWords(
        "has a full card", "Ask your IT helper to check its microSD card.", "Card full",
    ),
}
OTHER_FAULT = FaultWords(
    "isn’t working", "Unplug it, wait ten seconds and plug it in again.", "Not working",
)


def fault_words(fault: str | None, role: str) -> FaultWords | None:
    if fault in (None, "none"):
        return None
    own = MYSTERY_FAULTS if role == "mystery" else WHISPER_FAULTS
    return own.get(fault) or SHARED_FAULTS.get(fault) or OTHER_FAULT


def object_fault(db: sqlite3.Connection, object_id: str) -> FaultWords | None:
    row = db.execute(
        "SELECT o.role,s.fault FROM object o JOIN object_node a ON a.object_id=o.id"
        " JOIN node_state s ON s.node_id=a.node_id WHERE o.id=?",
        (object_id,),
    ).fetchone()
    return None if row is None else fault_words(row["fault"], row["role"])
