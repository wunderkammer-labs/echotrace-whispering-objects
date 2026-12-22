from hub.dashboard.dashboard_view import across
from hub.services.issue_rows import Context, moment
from hub.services.operation_snapshot import CloseSnapshot, HeardRank
from hub.services.routine_actions import Closing, ObjectReadiness, Opening
from hub.services.time import Moment

WORDS = ("No", "One", "Two", "Three", "Four", "Five", "Six", "Seven", "Eight", "Nine")
PURPOSE = {
    "whisper": "Whisper",
    "conclusion": "Conclusion",
    "general": "General prompt",
    "prompt": "Prompt",
}


def _word(count: int, upper: bool = False) -> str:
    if count < len(WORDS):
        word = WORDS[count]
        return word if upper or count == 0 else word.lower()
    return str(count)


def _join(names: list[str]) -> str:
    if len(names) <= 1:
        return "".join(names)
    if len(names) == 2:
        return f"{names[0]} and {names[1]}"
    return ", ".join(names[:-1]) + f" and {names[-1]}"


def object_checks(
    row: ObjectReadiness, now: Moment, timezone: str, main_language: str = "",
) -> list[dict[str, object]]:
    context = Context(now.wall_ms, timezone, 0)
    checks: list[dict[str, object]] = []
    if row.state == "Unassigned":
        checks.append({
            "label": "Responding", "ok": False,
            "text": "Choose a node for this object on its Story page.",
        })
    elif row.state in ("Ready", "Older settings"):
        checks.append({"label": "Responding", "ok": True, "text": ""})
    elif row.state == "Checking":
        checks.append({"label": "Responding", "ok": None, "text": ""})
    elif row.fault is not None:
        checks.append({
            "label": "Responding", "ok": False,
            "text": f"It is connected but {row.fault.problem}. {row.fault.check}"
            " Then reconnect.",
        })
    else:
        since = moment(row.seen_ms, context, "") if row.seen_ms is not None else ""
        lead = f"Not heard since {since}. " if since else ""
        checks.append({
            "label": "Responding", "ok": False,
            "text": lead + "Check its power and network, then reconnect.",
        })
    if row.settings_ok is True:
        checks.append({"label": "Current settings", "ok": True, "text": ""})
    elif row.settings_ok is False:
        checks.append({
            "label": "Current settings", "ok": False,
            "text": "It is on older settings. Reconnect it to send your latest changes.",
        })
    elif row.state != "Unassigned":
        checks.append({"label": "Current settings", "ok": None, "text": ""})
    for item in row.files:
        purpose = PURPOSE.get(item.purpose, item.purpose.capitalize())
        if item.audio and item.transcript:
            checks.append({
                "label": f"{item.language} files", "ok": True,
                "text": f"{purpose} audio and transcript",
            })
            continue
        if not item.audio and not item.transcript:
            problem = f"{purpose} audio and transcript are missing. Add them"
        elif not item.audio:
            problem = f"{purpose} audio is missing. Add it"
        else:
            problem = f"{purpose} transcript is missing. Add it"
        checks.append({
            "label": f"{item.language} files", "ok": False,
            "text": f"{problem} on the Story page"
            + ("." if item.language == main_language else f", or unpublish {item.language}."),
        })
    return checks


def _missing_summary(view: Opening) -> str:
    phrases = []
    for row in view.objects:
        languages: list[str] = []
        for item in row.files:
            if not (item.audio and item.transcript) and item.language not in languages:
                languages.append(item.language)
        if not languages:
            continue
        if len(languages) == 1:
            phrases.append(f"{row.name} is missing a file in {languages[0]}.")
        else:
            phrases.append(f"{row.name} is missing files in {_join(languages)}.")
    return " ".join(phrases)


def _missing_advice(languages: list[str], main: str) -> str:
    others = [name for name in languages if name != main]
    if len(languages) == 1:
        name = languages[0]
        body = f"{name} is published, so every object needs its {name} files."
        fix = "Add the missing file on the Story page"
    else:
        body = f"{_join(languages)} are published, so every object needs their files."
        fix = "Add the missing files on the Story page"
    if not others:
        return f"{body} {fix}."
    if len(others) == len(languages) and len(languages) > 1:
        return f"{body} {fix}, or unpublish one of them."
    return f"{body} {fix}, or unpublish {_join(others)}."


def _open_body(view: Opening, running: str) -> tuple[str, str]:
    silent = [row.name for row in view.objects if row.state == "Not responding"]
    unassigned = [row.name for row in view.objects if row.state == "Unassigned"]
    parts = []
    if silent:
        parts.append(f"{_join(silent)} silent")
    if unassigned:
        parts.append(f"{_join(unassigned)} unassigned")
    names = _join(silent + unassigned)
    plural = len(silent) + len(unassigned) > 1
    tail = "stay on the Issues list until they’re fixed." if plural else (
        "stays on the Issues list until it’s fixed."
    )
    return f"Open with {' and '.join(parts)}", f"{running} {names} {tail}"


def open_copy(
    view: Opening, opened: bool, opened_since: str, now: Moment, timezone: str,
) -> dict[str, str]:
    rows = view.objects
    total = len(rows)
    ready = sum(
        row.state == "Ready" and all(item.audio and item.transcript for item in row.files)
        for row in rows
    )
    answered = sum(row.state in ("Ready", "Older settings") for row in rows)
    silent = [row.name for row in rows if row.state == "Not responding"]
    unassigned = [row.name for row in rows if row.state == "Unassigned"]
    older = [row.name for row in rows if row.state == "Older settings"]
    running = "Objects start whispering to tokens and today’s figures start counting."
    summary = f"{ready} of {total} ready."
    if not view.complete:
        summary = f"Checking the objects. {answered} of {total} have answered."
    elif view.missing_languages:
        summary += f" {_missing_summary(view)}"
    elif silent:
        what = "them" if len(silent) > 1 else "it"
        summary += f" Reconnect {_join(silent)}, or open without {what}."
    elif unassigned:
        what = "them" if len(unassigned) > 1 else "it"
        summary += f" Choose a node for {_join(unassigned)}, or open without {what}."
    if view.complete and older:
        names = _join(older)
        verb = "are" if len(older) > 1 else "is"
        pronoun = "them" if len(older) > 1 else "it"
        summary += (
            f" {names} {verb} on older settings."
            f" Reconnect {pronoun} to send your latest changes."
        )
    if opened:
        return dict(summary=summary, title="The exhibit is already open",
                    body=f"It opened at {opened_since}. To end the day, use Close Exhibit.")
    if not view.complete:
        return dict(summary=summary, title="Waiting for the check",
                    body="Opening is available once every object has answered.")
    if not view.allowed:
        body = "Add a Mystery Object, a whispering object and a published main language on Story."
        if view.missing_languages:
            body = _missing_advice(list(view.missing_languages), view.main_language)
        return dict(summary=summary, title="Can’t open yet", body=body)
    if silent or unassigned:
        title, body = _open_body(view, running)
        return dict(summary=summary, title=title, body=body)
    name = _open_with_every(total) if ready == total else "Open the exhibit"
    return dict(summary=summary, title=name, body=running)


def _open_with_every(total: int) -> str:
    if total == 1:
        return "Open with its one object"
    if total == 2:
        return "Open with both objects"
    return f"Open with {total} objects"


def _counting(view: Closing) -> str:
    if not view.complete:
        return "Checking which tokens are still in the gallery."
    seen = [row for row in view.tokens if row.object_name is not None]
    lost = [row for row in view.tokens if row.object_name is None]
    tally = len(seen) + len(lost)
    if tally:
        verb = "has" if tally == 1 else "have"
        noun = "token" if tally == 1 else "tokens"
        counting = f"{_word(tally, True)} {noun} {verb} not come back."
    else:
        counting = "All tokens have come back."
    if seen:
        verb = "is" if len(seen) == 1 else "are"
        counting += f" {_word(len(seen), True)} {verb} still being seen in the gallery."
    return counting


def _heard_phrase(snapshot: CloseSnapshot) -> str:
    today = snapshot.today
    if today.whispering_objects and today.heard_objects >= today.whispering_objects:
        return across(today.whispering_objects, "whispering object")
    if today.heard_objects == 1:
        return "At one whispering object"
    if today.heard_objects:
        return f"Across {today.heard_objects} whispering objects"
    return ""


def close_cards(
    snapshot: CloseSnapshot, opened_since: str, view: Closing | None, now: Moment, timezone: str,
) -> dict[str, object]:
    today = snapshot.today
    seen = [] if view is None else [row for row in view.tokens if row.object_name is not None]
    lost = [] if view is None else [row for row in view.tokens if row.object_name is None]
    with_token = f"{len(seen)} still seen in the gallery" if seen else ""
    share = snapshot.conclusion_share
    timing = snapshot.typical_listening_ms
    since = f"Since {opened_since}" if opened_since else ""
    listening = "None yet" if timing is None else f"{timing / 60000:.0f} min"
    return {
        "counting": _counting(view) if view is not None else (
            "Checking which tokens are still in the gallery."
        ),
        "counts": [
            ("Checked out today", snapshot.checked_out, since),
            ("Came back", snapshot.returned, "Checked in"),
            ("Not back", today.tokens_out, with_token),
        ],
        "cards": [
            ("Tokens out", snapshot.checked_out, "Journeys today"),
            ("Conclusions reached", today.conclusions_reached,
             "None yet" if share is None else f"{share}% of journeys"),
            ("Whispers heard", today.whispers_heard, _heard_phrase(snapshot)),
            ("Typical listening time", listening, "First whisper to conclusion"),
        ],
        "seen": seen,
        "lost": lost,
        "most": _rank(snapshot.most_heard, snapshot.journeys_hearing_or_started_today),
        "least": least_heard(
            snapshot.most_heard, snapshot.least_heard, snapshot.journeys_hearing_or_started_today,
        ),
        "raised": snapshot.issues_raised,
        "resolved": snapshot.issues_resolved,
    }


def least_heard(most: HeardRank, least: HeardRank, total: int) -> str | None:
    if most.names and least.names == most.names:
        return None
    return _rank(least, total)


def _rank(rank: HeardRank, total: int) -> str:
    if not rank.names:
        return "None yet"
    unit = "journey" if total == 1 else "journeys"
    return f"{', '.join(rank.names)}, {rank.journeys} of {total} {unit}"
