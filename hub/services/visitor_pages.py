import re
import sqlite3
from dataclasses import dataclass
from pathlib import Path
from typing import Any, cast

from hub.services import cards, report_resources, visitor_assets
from hub.services.assets import asset_path
from hub.services.languages import rows as language_rows
from hub.services.visits import installation
from shared.incidents import record

LANGUAGE_COOKIE = "echotrace_visit_language"


@dataclass(frozen=True, kw_only=True)
class TranscriptRequest:
    public_id: str
    query_language: str = ""
    cookie_language: str = ""
    accept_language: str = ""
    language_id: str | None = None
    media_prefix: str = "/visit/media/picture"
    logo_prefix: str = "/visit/media/logo"
    font_prefix: str = "/visit/fonts"
    include_closed: bool = True
    allow_empty: bool = False
    staff_media: bool = False


def _missing(kind: str, digest: object, error: Exception | None = None) -> None:
    record(
        "visitor", "content_unavailable", "failed", reason="" if error else "missing",
        error=error, repeats=True, kind=kind, digest=digest,
    )


def _first_letter_upper(name: str) -> str:
    return name[:1].upper() + name[1:]


def published_languages(db: sqlite3.Connection, story_id: str) -> list[dict[str, Any]]:
    result = []
    for row in language_rows(db, story_id):
        if not row["published"]:
            continue
        label = _first_letter_upper(row["native_name"] or row["name"])
        result.append(
            {
                "id": row["id"],
                "tag": row["tag"] or "und",
                "name": row["name"],
                "native_name": row["native_name"],
                "label": label,
                "direction": row["direction"],
                "main": bool(row["main"]),
            }
        )
    return result


def _valid_language(
    languages: list[dict[str, Any]], language_id: str | None
) -> dict[str, Any] | None:
    if not language_id:
        return None
    return next((language for language in languages if language["id"] == language_id), None)


def _parse_accept_language(header: str) -> list[tuple[float, int, str]]:
    ranges: list[tuple[float, int, str]] = []
    for index, part in enumerate(header.split(",")):
        pieces = [piece.strip() for piece in part.split(";")]
        tag = pieces[0].lower()
        if not tag or tag == "*" or not re_tag(tag):
            continue
        quality = 1.0
        valid = True
        for piece in pieces[1:]:
            if piece.lower().startswith("q="):
                try:
                    quality = float(piece[2:])
                except ValueError:
                    valid = False
                    break
                if not 0 <= quality <= 1:
                    valid = False
                    break
        if valid and quality > 0:
            ranges.append((quality, index, tag))
    return sorted(ranges, key=lambda item: (-item[0], item[1]))


def re_tag(tag: str) -> bool:
    return bool(re.fullmatch(r"[a-z]{1,8}(?:-[a-z0-9]{1,8})*", tag))


def match_accept_language(header: str, languages: list[dict[str, Any]]) -> dict[str, Any] | None:
    ranges = _parse_accept_language(header)
    for _, _, wanted in ranges:
        found = next(
            (language for language in languages if language["tag"].lower() == wanted),
            None,
        )
        if found is not None:
            return found
    for _, _, wanted in ranges:
        primary = wanted.split("-")[0]
        found = next(
            (
                language for language in languages
                if language["tag"].lower().split("-")[0] == primary
            ),
            None,
        )
        if found is not None:
            return found
    return None


def choose_language(
    languages: list[dict[str, Any]],
    *,
    query: str = "",
    cookie: str = "",
    accept_language: str = "",
) -> tuple[dict[str, Any] | None, bool]:
    selected = _valid_language(languages, query)
    if selected is not None:
        return selected, True
    selected = _valid_language(languages, cookie)
    if selected is not None:
        return selected, False
    selected = match_accept_language(accept_language, languages)
    if selected is not None:
        return selected, False
    selected = next((language for language in languages if language["main"]), None)
    if selected is None and languages:
        selected = languages[0]
    return selected, False


def _story_and_languages(db: sqlite3.Connection) -> tuple[str, sqlite3.Row, list[dict[str, Any]]]:
    hub = installation(db)
    story_id = hub["story_id"]
    if not story_id:
        return "", hub, []
    story = db.execute("SELECT id,name FROM story WHERE id=?", (story_id,)).fetchone()
    if story is None:
        return "", hub, []
    return str(story["name"]), hub, published_languages(db, story_id)


def object_role(db: sqlite3.Connection, public_id: str) -> str | None:
    row = db.execute(
        "SELECT o.role FROM object o JOIN installation i ON i.story_id=o.story_id"
        " WHERE o.public_id=? AND o.removed_ms IS NULL",
        (public_id,),
    ).fetchone()
    return None if row is None else str(row["role"])


def _object_lookup(
    db: sqlite3.Connection, public_id: str, *, require_role: str | None = None
) -> sqlite3.Row | None:
    query = (
        "SELECT o.*, p.description AS picture_description, p.asset_digest,"
        " p.phone_digest, p.width_px, p.height_px, p.name AS picture_name"
        " FROM object o JOIN installation i ON i.story_id=o.story_id"
        " LEFT JOIN object_picture p ON p.object_id=o.id"
        " WHERE o.public_id=? AND o.removed_ms IS NULL"
    )
    parameters: tuple[object, ...] = (public_id,)
    if require_role is not None:
        query += " AND o.role=?"
        parameters += (require_role,)
    return cast(sqlite3.Row | None, db.execute(query, parameters).fetchone())


def _picture(
    row: sqlite3.Row,
    assets: Path | None,
    *,
    public_prefix: str | None,
    staff_media: bool = False,
) -> dict[str, Any] | None:
    digest = row["phone_digest"] or row["asset_digest"]
    if not digest or assets is None or public_prefix is None:
        return None
    try:
        path = asset_path(assets, str(digest))
    except (OSError, ValueError) as error:
        _missing("picture", digest, error)
        return None
    if not path.is_file():
        _missing("picture", digest)
        return None
    url = f"/assets/{digest}" if staff_media else f"{public_prefix}/{row['public_id']}/{digest}"
    return {
        "url": url,
        "digest": digest,
        "description": row["picture_description"] or "",
        "width": row["width_px"],
        "height": row["height_px"],
    }


def _logo_url(logo_digest: str | None, assets: Path | None, prefix: str) -> tuple[str, str]:
    if logo_digest and assets is not None:
        try:
            if asset_path(assets, logo_digest).is_file():
                return f"{prefix}/{logo_digest}", "Museum logo"
        except (OSError, ValueError) as error:
            _missing("logo", logo_digest, error)
    return f"{prefix}/echotrace", "echotrace logo"


def _light_on(db: sqlite3.Connection, object_id: str) -> bool:
    override = db.execute(
        "SELECT light FROM object_override WHERE object_id=?", (object_id,)
    ).fetchone()
    if override is not None and override["light"] is not None:
        return bool(override["light"])
    defaults = db.execute("SELECT light FROM object_defaults WHERE id=1").fetchone()
    return bool(defaults["light"]) if defaults is not None else True


def _text_is_latin(text: str) -> bool:
    return all(not character.isalpha() or ord(character) < 0x0250 for character in text)


def _transcript_revision(
    db: sqlite3.Connection, object_id: str, language_id: str, purpose: str
) -> sqlite3.Row | None:
    return cast(
        sqlite3.Row | None,
        db.execute(
            "SELECT id, transcript_digest FROM content_revision"
            " WHERE object_id=? AND language_id=? AND purpose=? AND current=1",
            (object_id, language_id, purpose),
        ).fetchone(),
    )


def _transcript_text(
    db: sqlite3.Connection, row: sqlite3.Row | None, assets: Path | None, purpose: str
) -> str | None:
    if row is None or not row["transcript_digest"] or assets is None:
        return None
    try:
        path = asset_path(assets, str(row["transcript_digest"]))
        text = path.read_text(encoding="utf-8")
    except (OSError, ValueError) as error:
        _missing("transcript", row["transcript_digest"], error)
        return None
    if purpose == "whisper":
        stripped = text.strip()
        return stripped or None
    return text


def _paragraphs(text: str) -> list[str]:
    normalized = text.replace("\r\n", "\n").replace("\r", "\n")
    stripped = normalized.strip()
    if not stripped:
        return []
    return re.split(r"\n[ \t]*\n", stripped)


def _story_script_texts(
    db: sqlite3.Connection, assets: Path | None, story_id: str
) -> list[str]:
    if assets is None or not story_id:
        return []
    rows = db.execute(
        "SELECT r.transcript_digest FROM content_revision r"
        " JOIN object o ON o.id=r.object_id"
        " JOIN language l ON l.id=r.language_id"
        " WHERE o.story_id=? AND o.removed_ms IS NULL AND r.current=1"
        " AND l.removed_ms IS NULL AND r.purpose IN ('prompt','general','conclusion')",
        (story_id,),
    ).fetchall()
    texts: list[str] = []
    for row in rows:
        digest = row["transcript_digest"]
        if not digest:
            continue
        try:
            path = asset_path(assets, str(digest))
            texts.append(path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as error:
            _missing("transcript", digest, error)
    return texts


def _language_labels(db: sqlite3.Connection, story_id: str) -> list[str]:
    if not story_id:
        return []
    rows = db.execute(
        "SELECT name,native_name FROM language WHERE story_id=? AND removed_ms IS NULL",
        (story_id,),
    ).fetchall()
    return [str(row["native_name"] or row["name"] or "") for row in rows]


def _fonts_and_stack(
    texts: list[str], latin: bool
) -> tuple[list[report_resources.Font], str, str]:
    selected = visitor_assets.fonts_for_public(texts)
    return (
        selected,
        visitor_assets.font_stack(selected),
        visitor_assets.display_font_stack(selected, latin),
    )


def transcript_page(
    db: sqlite3.Connection,
    assets: Path,
    request: TranscriptRequest,
) -> dict[str, Any] | None:
    story_name, hub, languages = _story_and_languages(db)
    row = _object_lookup(db, request.public_id, require_role="whisper")
    if row is None or not languages:
        return None
    if request.language_id is not None:
        selected = _valid_language(languages, request.language_id)
        set_cookie = False
    else:
        selected, set_cookie = choose_language(
            languages,
            query=request.query_language,
            cookie=request.cookie_language,
            accept_language=request.accept_language,
        )
    if selected is None:
        return None
    revision = _transcript_revision(db, row["id"], selected["id"], "whisper")
    raw_text = _transcript_text(db, revision, assets, "whisper")
    if raw_text is None and not request.allow_empty:
        return None
    text = raw_text or ""
    paragraphs = _paragraphs(text)
    if not paragraphs and not request.allow_empty:
        return None
    picture = _picture(
        row, assets, public_prefix=request.media_prefix, staff_media=request.staff_media
    )
    logo_digest = hub["logo_digest"]
    logo_url, logo_alt = _logo_url(logo_digest, assets, request.logo_prefix)
    light = _light_on(db, row["id"])
    closed = (not bool(hub["is_open"])) if request.include_closed else False
    rtl = selected["direction"] == "rtl"
    guidance_light = "Stay near the object until its light changes."
    if rtl and selected["tag"].lower().startswith("ar"):
        guidance_light = "ابقَ قرب القطعة حتى يتغيّر ضوؤها."
    guidance_off = cards.page_lines(db, selected["id"])["reading"]
    page_text = [
        story_name, row["name"], row["location"], selected["label"], *paragraphs,
        "Choose a language", guidance_light, guidance_off,
        "The exhibit is closed, so the objects are quiet. You can still read.",
        "", logo_alt,
    ]
    for language in languages:
        page_text.append(language["label"])
    latin = _text_is_latin(str(row["name"]))
    fonts, body_font, display_font = _fonts_and_stack([str(item) for item in page_text], latin)
    return {
        "kind": "transcript",
        "story_name": story_name,
        "object": {
            "id": row["id"],
            "public_id": row["public_id"],
            "name": row["name"],
            "location": row["location"],
        },
        "picture": picture,
        "language": selected,
        "languages": languages,
        "paragraphs": paragraphs,
        "lead": True,
        "light": light,
        "closed": closed,
        "guidance_light": guidance_light,
        "guidance_off": guidance_off,
        "logo_url": logo_url,
        "logo_alt": logo_alt,
        "wifi_name": hub["wifi_name"],
        "fonts": fonts,
        "font_faces_css": visitor_assets.font_faces_css(fonts, request.font_prefix),
        "body_font": body_font,
        "display_font": display_font,
        "rtl": rtl,
        "latin": latin,
        "cookie_language": selected["id"] if set_cookie else None,
    }


def preview_transcript(
    db: sqlite3.Connection,
    assets: Path,
    public_id: str,
    *,
    language_id: str | None = None,
    media_prefix: str = "/assets",
    logo_prefix: str = "/visitor-media/logo",
    font_prefix: str = "/visitor-media/fonts",
) -> dict[str, Any] | None:
    return transcript_page(
        db,
        assets,
        TranscriptRequest(
            public_id=public_id,
            language_id=language_id,
            media_prefix=media_prefix,
            logo_prefix=logo_prefix,
            font_prefix=font_prefix,
            include_closed=False,
            allow_empty=True,
            staff_media=True,
        ),
    )


def preview_mystery(
    db: sqlite3.Connection,
    assets: Path,
    public_id: str,
    *,
    language_id: str | None = None,
    logo_prefix: str = "/visitor-media/logo",
    font_prefix: str = "/visitor-media/fonts",
) -> dict[str, Any] | None:
    _story_name, _hub, languages = _story_and_languages(db)
    row = _object_lookup(db, public_id, require_role="mystery")
    if row is None or not languages:
        return None
    selected = _valid_language(languages, language_id)
    if selected is None:
        selected = next((language for language in languages if language["main"]), languages[0])
    revision = _transcript_revision(db, row["id"], selected["id"], "conclusion")
    text = _transcript_text(db, revision, assets, "conclusion")
    if text and _paragraphs(text):
        snapshot: dict[str, Any] = {
            "state": "placed",
            "kind": "conclusion",
            "text": text,
            "language": {
                "name": selected["name"],
                "tag": selected["tag"],
                "direction": selected["direction"],
            },
            "owner": None,
        }
    else:
        snapshot = {"state": "waiting"}
    return mystery_page(
        db,
        assets,
        public_id,
        snapshot,
        logo_prefix=logo_prefix,
        media_prefix="/assets",
        font_prefix=font_prefix,
        staff_media=True,
    )


def mystery_page(
    db: sqlite3.Connection,
    assets: Path,
    public_id: str,
    snapshot: dict[str, Any] | None,
    *,
    logo_prefix: str = "/visit/media/logo",
    media_prefix: str = "/visit/media/picture",
    font_prefix: str = "/visit/fonts",
    staff_media: bool = False,
    include_closed: bool = True,
    cookie_language: str = "",
) -> dict[str, Any] | None:
    story_name, hub, languages = _story_and_languages(db)
    row = _object_lookup(db, public_id, require_role="mystery")
    waiting_language = next(
        (item for item in languages if item["id"] == cookie_language),
        next((item for item in languages if item["main"]), None),
    )
    own_line = cards.language_copy(
        db, waiting_language["id"] if waiting_language else None,
    )[2]["place"]
    waiting_line = own_line or cards.PAGE_LINES["place"]
    if not own_line:
        waiting_language = None
    if row is None or snapshot is None:
        return None
    picture = _picture(
        row, assets, public_prefix=media_prefix, staff_media=staff_media
    )
    logo_url, logo_alt = _logo_url(hub["logo_digest"], assets, logo_prefix)
    paragraphs: list[str] = []
    kind = ""
    language = {"id": "", "tag": "und", "name": "", "label": "", "direction": "ltr", "main": False}
    state = str(snapshot["state"])
    if state == "placed":
        text = str(snapshot["text"])
        paragraphs = _paragraphs(text)
        kind = str(snapshot["kind"])
        feed_language = snapshot["language"]
        language = {
            "id": feed_language.get("id", ""),
            "tag": feed_language["tag"],
            "name": feed_language["name"],
            "label": feed_language["name"],
            "direction": feed_language.get("direction", "ltr"),
            "main": False,
        }
    latin = _text_is_latin(str(row["name"]))
    rtl = language["direction"] == "rtl" if state == "placed" else False
    page_text = [
        story_name, row["name"], row["location"], *paragraphs,
        waiting_line,
        "The exhibit is closed",
        "The Mystery Object reads tokens again when the exhibit opens.",
        "Your token is out. You can keep reading; this page changes when a token is placed again.",
        "", logo_alt,
        *_language_labels(db, str(hub["story_id"] or "")),
        *_story_script_texts(db, assets, str(hub["story_id"] or "")),
    ]
    for language_row in [language, *languages]:
        if language_row["label"]:
            page_text.append(language_row["label"])
    fonts, body_font, display_font = _fonts_and_stack(page_text, latin)
    return {
        "kind": "mystery",
        "story_name": story_name,
        "object": {
            "id": row["id"],
            "public_id": row["public_id"],
            "name": row["name"],
            "location": row["location"],
        },
        "picture": picture,
        "paragraphs": paragraphs,
        "lead": kind == "conclusion",
        "placed_kind": kind,
        "language": language,
        "logo_url": logo_url,
        "logo_alt": logo_alt,
        "wifi_name": hub["wifi_name"],
        "fonts": fonts,
        "font_faces_css": visitor_assets.font_faces_css(fonts, font_prefix),
        "body_font": body_font,
        "display_font": display_font,
        "rtl": rtl,
        "latin": latin,
        "initial_state": state,
        "waiting_line": waiting_line,
        "waiting_language": waiting_language or {"tag": "en", "direction": "ltr"},
        "feed_url": f"/visit/mystery/{row['public_id']}",
        "closed": (not bool(hub["is_open"])) if include_closed else False,
    }


def unavailable_page(db: sqlite3.Connection, assets: Path | None = None) -> dict[str, Any]:
    story_name, hub, _ = _story_and_languages(db)
    logo_url, logo_alt = _logo_url(hub["logo_digest"], assets, "/visit/media/logo")
    story_label = story_name or "this exhibition"
    texts = [
        "Nothing to read here",
        "This card may be from an exhibition that has ended, or the link was typed wrong.",
        f"The cards beside the objects in {story_label} open their transcripts.",
        logo_alt,
    ]
    fonts, body_font, display_font = _fonts_and_stack(texts, True)
    return {
        "kind": "unavailable",
        "story_name": story_name or "this exhibition",
        "story": story_name,
        "message": texts[2],
        "logo_url": logo_url,
        "logo_alt": logo_alt,
        "fonts": fonts,
        "font_faces_css": visitor_assets.font_faces_css(fonts),
        "body_font": body_font,
        "display_font": display_font,
        "rtl": False,
        "latin": True,
    }


def public_picture(
    db: sqlite3.Connection, assets: Path, public_id: str, digest: str
) -> tuple[Path, str] | None:
    row = db.execute(
        "SELECT p.asset_digest,p.phone_digest,a.media_type FROM object o"
        " JOIN installation i ON i.story_id=o.story_id"
        " JOIN object_picture p ON p.object_id=o.id"
        " JOIN asset a ON a.digest=COALESCE(p.phone_digest,p.asset_digest)"
        " WHERE o.public_id=? AND o.removed_ms IS NULL AND o.role IN ('whisper','mystery')",
        (public_id,),
    ).fetchone()
    if row is None:
        return None
    allowed = row["phone_digest"] or row["asset_digest"]
    if digest != allowed:
        return None
    try:
        return asset_path(assets, digest), str(row["media_type"])
    except (OSError, ValueError) as error:
        _missing("picture", digest, error)
        return None
