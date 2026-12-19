import argparse
from contextlib import closing
from pathlib import Path

from hub import __version__
from hub.db.store import connect, migrate, open_current
from hub.services.visits import installation


def check(root: Path, version: str, migrate_database: bool) -> None:
    if __version__ != version:
        raise ValueError("The installed package does not match the release manifest.")
    with closing(connect(root / "hub.db", readonly=not migrate_database)) as db:
        if migrate_database:
            migrate(db)
            db.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        open_current(db)
        if db.execute("PRAGMA quick_check").fetchone()[0] != "ok" or installation(db)["is_open"]:
            raise ValueError("The candidate installation could not open the saved exhibit.")
    if not migrate_database:
        from weasyprint import HTML  # type: ignore[import-untyped]

        from hub.dashboard.staff import application

        if not (HTML(string="<p>echotrace</p>").write_pdf() or b"").startswith(b"%PDF"):
            raise ValueError("The PDF engine is unavailable.")
        data = Path(__file__).with_name("data")
        if not all(data.joinpath(path).is_file() for path in (
            "language_catalogue.json", "report_fonts/NotoSans.ttf",
        )):
            raise ValueError("The release is missing language or font data.")
        app = application(root.parents[1])
        for name in ("staff/login.html", "staff/system.html", "staff/hub_restarting.html"):
            app.jinja_env.get_template(name)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=("prepare", "check"))
    parser.add_argument("version")
    parser.add_argument("root", type=Path)
    args = parser.parse_args()
    check(args.root, args.version, args.mode == "prepare")


if __name__ == "__main__":
    main()
