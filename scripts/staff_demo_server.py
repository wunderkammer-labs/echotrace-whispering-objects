import argparse
import time
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from flask import Blueprint, Flask, abort, render_template

from hub.dashboard.staff import application, session_digest
from hub.db.store import connect, mutation, open_current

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
}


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
                0 if scenario in ("closed", "fresh") else 1,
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
                        1 if scenario in ("all-active", "staff") else active,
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
                    {"staff": "account-3", "one-administrator": "account-2"}.get(
                        scenario, "account-1"
                    ),
                    now,
                    now + 86_400_000,
                ),
            )
            for position, name in enumerate(OBJECTS):
                db.execute(
                    "INSERT INTO object (id, story_id, public_id, role, name, position, added_ms)"
                    " VALUES (?, 'story-1', ?, ?, ?, ?, ?)",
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
                    (f"node-{position + 1}", now - (SILENT_MS_AGO if position == 0 else 30_000)),
                )
            db.execute("INSERT INTO token (id, number, battery) VALUES ('token-1', '07', 'low')")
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
    demo_application(root).run(host="127.0.0.1", port=args.port, threaded=True)


if __name__ == "__main__":
    main()
