import argparse
import json
import sqlite3
import threading
import time
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from flask import Blueprint, Flask, abort, render_template

from hub.dashboard.staff import application, current_database, session_digest
from hub.db.store import connect, mutation, open_current
from hub.services import pairing
from hub.services.time import Moment

SCENARIOS = (
    "ready",
    "closed",
    "fix-now",
    "check-today",
    "fresh",
    "first-login",
    "all-active",
    "staff",
    "many-accounts",
    "one-administrator",
    "tokens",
    "tokens-closed",
    "tokens-staff",
)
COMPONENT_DEMOS = (
    "buttons",
    "chips",
    "dialogs",
    "fields",
    "navigation",
    "quick-actions",
    "selects",
    "tables",
    "tabs",
    "toasts",
)
STORY_NAME = "The Lantern Case"
OPENED_MS_AGO = 5 * 3_600_000
DEMO_GENERATION = "00000000-0000-4000-8000-000000000001"
DEMO_SESSION = "session-1"
DEMO_PASSWORD = "lantern-demo-1"
DEMO_CREDENTIAL = (
    "scrypt$32768$8$1$411bec27bdae3e65fb51a878d3418a9b$299188e8d9699b3d89429881d938c7ca"
    "848d9c3c8d26c2ad819b633cdcc650738b71cf47b4998ffada46a9666a227404fc2cfccb9742e9da78b"
    "f6273493a3f96"
)
ACCOUNTS = (
    ("account-1", "dana.reyes", "Dana Reyes", "administrator", 1),
    ("account-2", "sam.okafor", "Sam Okafor", "administrator", 1),
    ("account-3", "priya.nair", "Priya Nair", "staff", 0),
    ("account-4", "leo.martins", "Leo Martins", "staff", 1),
    ("account-5", "ana.kowalski", "Ana Kowalski", "staff", 0),
)
MORE_ACCOUNTS = (
    ("account-6", "nadia.haddad", "Nadia Haddad", "staff", 1),
    ("account-7", "ben.carter", "Ben Carter", "staff", 1),
    ("account-8", "lucia.romano", "Lucia Romano", "staff", 1),
    ("account-9", "kenji.mori", "Kenji Mori", "staff", 1),
    ("account-10", "ruth.adeyemi", "Ruth Adeyemi", "staff", 1),
    ("account-11", "owen.brooks", "Owen Brooks", "administrator", 1),
    ("account-12", "grace.lin", "Grace Lin", "staff", 1),
    ("account-13", "tomas.herrera", "Tomás Herrera", "staff", 1),
    ("account-14", "marta.silva", "Marta Silva", "staff", 1),
)
SILENT_MS_AGO = 40 * 60_000
OBJECTS = ("Lantern Case", "Gallery Clock", "Archivist Desk", "Ship's Wheel", "Sealed Letter")
SILENT = ("silent/object-1", "object", "not_responding", "fix_now", "object-1")
BATTERY = ("battery/token-1", "token", "battery_low", "check_today", None)
ISSUES: dict[str, tuple[tuple[str, str, str, str, str | None], ...]] = {
    "ready": (),
    "closed": (),
    "fix-now": (SILENT, BATTERY),
    "check-today": (BATTERY,),
    "tokens": (SILENT, BATTERY),
    "tokens-closed": (),
    "tokens-staff": (SILENT, BATTERY),
}


def clock_at(now_ms: int, hour: int, minute: int) -> int:
    zone = ZoneInfo("America/Detroit")
    local = datetime.fromtimestamp(now_ms / 1000, zone)
    return int(local.replace(hour=hour, minute=minute, second=0, microsecond=0).timestamp() * 1000)


def hour_at(now_ms: int) -> int:
    return datetime.fromtimestamp(now_ms / 1000, ZoneInfo("America/Detroit")).hour


def seed_tokens(db: sqlite3.Connection, now: int, scenario: str) -> None:
    closed = scenario == "tokens-closed"
    opened = now - OPENED_MS_AGO
    for position, name in enumerate(TOKEN_OBJECTS):
        db.execute(
            "INSERT INTO object (id, story_id, public_id, role, name, position, added_ms)"
            " VALUES (?, 'story-1', ?, ?, ?, ?, ?)",
            (
                f"object-{position + 1}",
                f"OBJECT-{position + 1}",
                "mystery" if position == len(TOKEN_OBJECTS) - 1 else "whisper",
                name,
                position,
                opened,
            ),
        )
    db.execute(
        "INSERT INTO object (id, story_id, public_id, role, name, position, added_ms)"
        " VALUES ('object-6', 'story-1', 'OBJECT-6', 'whisper', 'The Keeper''s Chest', 5, ?)",
        (opened,),
    )
    for language_id, tag, name in TOKEN_LANGUAGES:
        db.execute(
            "INSERT INTO language (id, story_id, tag, name, published)"
            " VALUES (?, 'story-1', ?, ?, 1)",
            (language_id, tag, name),
        )
    zone = ZoneInfo("America/Detroit")
    local = datetime.fromtimestamp(now / 1000, zone)
    day = datetime(local.year, local.month, local.day, tzinfo=zone)
    for row in TOKEN_CLOSED_ROWS if closed else TOKEN_OPEN_ROWS:
        number, state, when, language, heard, battery, seen = row[:7]
        status_ms = (
            clock_at(now, *when[1:])
            if isinstance(when, tuple)
            else now + int(when * 60_000)
        )
        seen_ms = None
        seen_object = None
        if seen is not None:
            position, at = seen
            seen_object = f"object-{position + 1}"
            seen_ms = (
                clock_at(now, *at[1:]) if isinstance(at, tuple) else now + int(at * 60_000)
            )
        db.execute(
            "INSERT INTO token (id, number, state, status_ms, last_seen_ms,"
            " last_seen_object_id, battery) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (f"token-{number}", number, state, status_ms, seen_ms, seen_object, battery),
        )
        if closed or state != "out":
            continue
        if language is None:
            continue
        db.execute(
            "INSERT INTO journey (id, story_id, checkout_language_id, checkout_language_name,"
            " checkout_ms, checkout_day, checkout_hour, timezone, offset_minutes, checkout_boot,"
            " checkout_mono_ms, checkout_confirmed, result, conclusion_ms)"
            " VALUES (?, 'story-1', ?, ?, ?, ?, ?, 'America/Detroit', -300, 'boot-1', 0, 1, ?,"
            " ?)",
            (
                f"journey-{number}",
                LANGUAGE_IDS[language],
                language,
                status_ms,
                day.date().isoformat(),
                hour_at(status_ms),
                "finished" if row[7] else "in_progress",
                status_ms + 45 * 60_000 if row[7] else None,
            ),
        )
        db.execute(
            "INSERT INTO active_visit (token_id, journey_id, generation, language_id,"
            " eligibility_epoch) VALUES (?, ?, 1, ?, ?)",
            (f"token-{number}", f"journey-{number}", LANGUAGE_IDS[language], now),
        )
        for position in range(len(TOKEN_OBJECTS) - 1):
            db.execute(
                "INSERT INTO journey_object (journey_id, object_id, object_name, location,"
                " noticed, started, heard) VALUES (?, ?, ?, ?, 1, 1, ?)",
                (
                    f"journey-{number}",
                    f"object-{position + 1}",
                    TOKEN_OBJECTS[position],
                    TOKEN_OBJECTS[position],
                    int(position in heard),
                ),
            )
    if closed:
        for number, hour, minute in TOKEN_CLOSED_JOURNEYS:
            language = "Spanish" if number in ("09", "12", "17") else "English"
            checkout_ms = clock_at(now, hour, minute)
            db.execute(
                "INSERT INTO journey (id, story_id, checkout_language_id, checkout_language_name,"
                " checkout_ms, checkout_day, checkout_hour, timezone,"
                " offset_minutes, checkout_boot,"
                " checkout_mono_ms, checkout_confirmed, result)"
                " VALUES (?, 'story-1', ?, ?, ?, ?, ?,"
                " 'America/Detroit', -300, 'boot-1', 0, 1, 'in_progress')",
                (
                    f"journey-{number}",
                    LANGUAGE_IDS[language],
                    language,
                    checkout_ms,
                    day.date().isoformat(),
                    hour_at(checkout_ms),
                ),
            )
    for extra in range(31, 51):
        if closed or extra > 35:
            state = "desk"
            extra_when: int | tuple[str, int, int] = ("clock", 17, 4) if closed else -180
            battery = "low" if closed and extra == 41 else "ok"
        else:
            state = "out"
            extra_when = -(190 + 5 * (extra - 31))
            battery = "ok"
        status_ms = (
            clock_at(now, *extra_when[1:])
            if isinstance(extra_when, tuple)
            else now + extra_when * 60_000
        )
        db.execute(
            "INSERT INTO token (id, number, state, status_ms, battery)"
            " VALUES (?, ?, ?, ?, ?)",
            (f"token-{extra}", str(extra), state, status_ms, battery),
        )
    for offset, (number, beacon) in enumerate(TOKEN_REGISTERED):
        db.execute(
            "INSERT INTO activity_log (actor_id, occurred_ms, kind, details)"
            " VALUES (NULL, ?, 'token_registered', ?)",
            (clock_at(now, 9, 5 * offset), json.dumps({"number": number, "beacon": beacon})),
        )
    for offset, (beacon, rssi) in enumerate(TOKEN_HEARD):
        db.execute(
            "INSERT INTO beacon_sighting (beacon_id, rssi, battery_mv, seen_wall_ms, seen_mono_ms)"
            " VALUES (?, ?, NULL, ?, 0)",
            (beacon, rssi, now - (offset + 1) * 30_000),
        )


TOKEN_SCENARIOS = ("tokens", "tokens-closed", "tokens-staff")
# The token boards draw fixed wall-clock times, so these scenarios freeze the clock.
FROZEN_CLOCK = {"tokens": (15, 15), "tokens-staff": (15, 15), "tokens-closed": (17, 10)}
TOKEN_OBJECTS = (
    "Archivist Desk",
    "Gallery Clock",
    "Lantern Case",
    "Entry Artifact",
    "Mystery Object",
)
TOKEN_LANGUAGES = (("language-1", "es", "Spanish"), ("language-2", "en", "English"))
LANGUAGE_IDS = {"English": "language-2", "Spanish": "language-1"}
TOKEN_REGISTERED = (
    ("23", "BC:2C:1A:9F:04:6B"),
    ("24", "BC:2C:1A:9F:04:71"),
    ("25", "BC:2C:1A:9F:04:7A"),
)
TOKEN_HEARD = (
    ("BC:2C:1A:9F:04:7E", -55),
    ("BC:2C:1A:9F:04:81", -65),
    ("BC:2C:1A:9F:05:12", -85),
)

SIMULATED_DELAY_MS = 800
SIMULATED_OBJECT = "object-6"
SIMULATED_TAG = "04:A2:2B:9A:1C:6B:80"
SIMULATED_TAGS = {
    "": "04:A2:2B:9A:1C:7D:14",
    "BC:2C:1A:9F:04:7E": "04:A2:2B:9A:1C:6B:80",
}

# number, state, when (minutes ago or a clock hour and minute), language,
# heard whisper positions, battery, last seen (object position and when), finished
TOKEN_OPEN_ROWS = (
    ("03", "out", -65, "English", (0, 1, 2, 3), "ok", (4, -2), True),
    ("05", "out", -55, "English", (0, 1, 2, 3), "ok", (4, -2), False),
    ("07", "out", -42, "English", (1, 3), "low", (1, -1), False),
    ("09", "out", -51, "Spanish", (0, 1, 3), "ok", (0, -0.5), False),
    ("12", "out", -38, "Spanish", (0, 1, 3), "ok", (0, -0.33), False),
    ("15", "desk", ("clock", 9, 15), None, (), "ok", None, False),
    ("17", "out", -42, "Spanish", (0, 1, 3), "ok", (3, -3), False),
    ("21", "desk", ("clock", 9, 15), None, (), "ok", None, False),
    ("24", "out", -132, "English", (1,), "very_low", (3, -133), False),
    ("27", "retired", -180, None, (), "ok", None, False),
    ("30", "lost", ("clock", 15, 10), None, (), "ok", (2, ("clock", 11, 52)), False),
)
TOKEN_CLOSED_ROWS = (
    ("03", "desk", ("clock", 17, 4), None, (), "ok", None, False),
    ("05", "desk", ("clock", 17, 4), None, (), "ok", None, False),
    ("07", "lost", ("clock", 17, 4), None, (), "low", (1, ("clock", 16, 58)), False),
    ("09", "desk", ("clock", 17, 4), None, (), "ok", None, False),
    ("12", "desk", ("clock", 17, 4), None, (), "ok", None, False),
    ("15", "desk", ("clock", 9, 25), None, (), "ok", None, False),
    ("17", "desk", ("clock", 17, 4), None, (), "ok", None, False),
    ("21", "desk", ("clock", 9, 25), None, (), "ok", None, False),
    ("24", "desk", ("clock", 17, 4), None, (), "ok", None, False),
    ("27", "retired", -180, None, (), "ok", None, False),
    ("30", "lost", ("clock", 15, 10), None, (), "ok", (2, ("clock", 11, 52)), False),
)
TOKEN_CLOSED_JOURNEYS = (
    ("03", 15, 30),
    ("05", 15, 40),
    ("07", 15, 50),
    ("09", 16, 0),
    ("12", 16, 26),
    ("17", 16, 5),
    ("24", 14, 52),
)


def day_at(now_ms: int, days: int, hour: int, minute: int) -> int:
    zone = ZoneInfo("America/Detroit")
    day = datetime.fromtimestamp(now_ms / 1000, zone).date() + timedelta(days=days)
    return int(datetime(day.year, day.month, day.day, hour, minute, tzinfo=zone).timestamp() * 1000)


def days_since_monday(now_ms: int) -> int:
    today = datetime.fromtimestamp(now_ms / 1000, ZoneInfo("America/Detroit")).date()
    back = today.weekday()
    return back if back >= 2 else back + 7


def seed(root: Path, scenario: str, theme: str = "default") -> None:
    if scenario not in SCENARIOS:
        raise ValueError(f"unknown scenario {scenario}")
    generation = root / "generations" / DEMO_GENERATION
    generation.mkdir(parents=True, exist_ok=True)
    (root / "current").write_text(DEMO_GENERATION)
    db_path = generation / "hub.db"
    db_path.unlink(missing_ok=True)
    db = connect(db_path)
    open_current(db)
    now = int(time.time() * 1000)
    if scenario in TOKEN_SCENARIOS:
        now = clock_at(now, *FROZEN_CLOCK[scenario])
    time.time = lambda: now / 1000
    with mutation(db):
        if scenario != "fresh":
            db.execute(
                "INSERT INTO story (id, name) VALUES ('story-1', ?)", (STORY_NAME,),
            )
        db.execute(
            "UPDATE installation SET installation_id='installation-1',"
            " recovery_id='recovery-1', story_id=?, is_open=?,"
            " timezone='America/Detroit'",
            (
                None if scenario == "fresh" else "story-1",
                0 if scenario in ("closed", "fresh", "tokens-closed") else 1,
            ),
        )
        if scenario != "fresh":
            opened = now - OPENED_MS_AGO
            db.execute(
                "INSERT INTO exhibit_session (id, story_id, opened_ms, closed_ms, close_reason)"
                " VALUES ('session-1', 'story-1', ?, ?, ?)",
                (
                    opened,
                    now - 3_600_000 if scenario == "closed" else None,
                    "close" if scenario == "closed" else None,
                ),
            )
            listed = ACCOUNTS + (MORE_ACCOUNTS if scenario == "many-accounts" else ())
            for account_id, username, full_name, role, active in listed:
                db.execute(
                    "INSERT INTO staff_account (id, username, full_name, email, role, active,"
                    " credential_hash, theme, temporary_password)"
                    " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (
                        account_id,
                        username,
                        full_name,
                        f"{username}@museum.org",
                        role,
                        1 if scenario in ("all-active", "staff", "tokens-staff") else active,
                        DEMO_CREDENTIAL,
                        theme,
                        int(
                            username == "leo.martins"
                            or (scenario == "first-login" and account_id == "account-1")
                        ),
                    ),
                )
            db.execute(
                "UPDATE staff_account SET last_login_ms=? WHERE id='account-2'",
                (day_at(now, -1, 16, 12),),
            )
            db.execute(
                "UPDATE staff_account SET last_login_ms=? WHERE id='account-3'",
                (day_at(now, 0, 9, 2),),
            )
            if scenario == "one-administrator":
                db.execute("UPDATE staff_account SET role='staff' WHERE id='account-1'")
                db.execute(
                    "UPDATE staff_account SET last_login_ms=? WHERE id='account-2'",
                    (int(datetime(2026, 11, 12, 9, 0, tzinfo=ZoneInfo("America/Detroit"))
                         .timestamp() * 1000),),
                )
            if scenario == "many-accounts":
                for account_id, logged_in in (
                    ("account-11", day_at(now, -days_since_monday(now), 15, 40)),
                    ("account-12", day_at(now, 0, 8, 15)),
                    ("account-14", day_at(now, -1, 11, 30)),
                ):
                    db.execute(
                        "UPDATE staff_account SET last_login_ms=? WHERE id=?",
                        (logged_in, account_id),
                    )
            db.execute(
                "INSERT INTO staff_session (digest, account_id, revision, last_activity_ms,"
                " expires_ms, persistent, csrf) VALUES (?, ?, 0, ?, ?, 0, 'demo-csrf')",
                (
                    session_digest(DEMO_SESSION),
                    {
                        "staff": "account-3",
                        "one-administrator": "account-2",
                        "tokens-staff": "account-3",
                    }.get(scenario, "account-1"),
                    now,
                    now + 86_400_000,
                ),
            )
            if scenario in TOKEN_SCENARIOS:
                seed_tokens(db, now, scenario)
            else:
                for position, name in enumerate(OBJECTS):
                    db.execute(
                        "INSERT INTO object (id, story_id, public_id, role, name,"
                        " position, added_ms) VALUES (?, 'story-1', ?, ?, ?, ?, ?)",
                        (
                            f"object-{position + 1}",
                            f"OBJECT-{position + 1}",
                            "mystery" if position == len(OBJECTS) - 1 else "whisper",
                            name,
                            position,
                            opened,
                        ),
                    )
                    db.execute(
                        "INSERT INTO node (id, role, expected_release, credential_id)"
                        " VALUES (?, 'whisper', '2.0.0', ?)",
                        (f"node-{position + 1}", f"credential-{position + 1}"),
                    )
                    db.execute(
                        "INSERT INTO object_node (object_id, node_id) VALUES (?, ?)",
                        (f"object-{position + 1}", f"node-{position + 1}"),
                    )
                    db.execute(
                        "INSERT INTO node_state(node_id,boot,connection,hub_boot,release,protocol,"
                        "anchor_node_ms,anchor_hub_ms,sync_node_ms,sync_hub_ms,hello_seq,seen_ms)"
                        " VALUES (?,'b','c','h','2.0.0',1,0,0,0,0,0,?)",
                        (
                            f"node-{position + 1}",
                            now - (SILENT_MS_AGO if position == 0 else 30_000),
                        ),
                    )
                db.execute(
                    "INSERT INTO token (id, number, battery) VALUES ('token-1', '07', 'low')"
                )
            issues = ISSUES.get(scenario, ())
            for index, (key, subject, kind, level, object_id) in enumerate(issues):
                db.execute(
                    "INSERT INTO issue_fact (id, story_id, object_id, subject,"
                    " kind, level, raised_ms) VALUES (?, 'story-1', ?, ?, ?, ?, ?)",
                    (f"fact-{index}", object_id, subject, kind, level, now - 600_000),
                )
                db.execute(
                    "INSERT INTO active_issue (key, fact_id) VALUES (?, ?)", (key, f"fact-{index}"),
                )
    db.close()


def demo_application(root: Path) -> Flask:
    app = application(root)
    demos = Blueprint(
        "demos",
        __name__,
        template_folder="component_demos/templates",
        static_folder="component_demos/static",
        static_url_path="/demo-static",
    )

    @demos.get("/components/<name>")
    def component_demo(name: str) -> str:
        if name not in COMPONENT_DEMOS:
            abort(404)
        return render_template(f"demos/{name}.html", active=None)

    app.register_blueprint(demos)
    return app


def simulate_reader(root: Path) -> None:
    # Token scenarios freeze time.time, so the delay counts reader ticks, not wall clock.
    ticks = max(1, SIMULATED_DELAY_MS // 200)
    first_seen: dict[str, int] = {}
    age = 0
    while True:
        time.sleep(0.2)
        db = connect(current_database(root))
        try:
            now_ms = int(time.time() * 1000)
            attempts = db.execute(
                "SELECT id, beacon_id FROM pairing_attempt WHERE tag IS NULL",
            ).fetchall()
            live = {row["id"] for row in attempts}
            first_seen = {key: value for key, value in first_seen.items() if key in live}
            for row in attempts:
                first_seen.setdefault(row["id"], age)
                if age - first_seen[row["id"]] < ticks:
                    continue
                now = Moment(now_ms, now_ms, "simulated-reader", True)
                pairing.receive(
                    db,
                    row["id"],
                    SIMULATED_TAGS.get(row["beacon_id"], SIMULATED_TAG),
                    now,
                    SIMULATED_OBJECT,
                )
            age += 1
        finally:
            db.close()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", required=True)
    parser.add_argument("--port", required=True, type=int)
    parser.add_argument("--scenario", required=True, choices=SCENARIOS)
    parser.add_argument("--theme", default="default", choices=("default", "high_contrast"))
    args = parser.parse_args()
    root = Path(args.root)
    root.mkdir(parents=True, exist_ok=True)
    seed(root, args.scenario, args.theme)
    threading.Thread(target=simulate_reader, args=(root,), daemon=True).start()
    demo_application(root).run(host="127.0.0.1", port=args.port, threaded=True)


if __name__ == "__main__":
    main()
