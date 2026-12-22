import json
from collections import Counter
from functools import lru_cache
from pathlib import Path
from typing import cast

CATALOGUE = Path(__file__).resolve().parents[1] / "data" / "language_catalogue.json"

COMMON_TAGS = ("ar", "zh", "nl", "en", "fr", "de", "hi", "it", "ja", "ko", "pt", "es")

Entry = dict[str, str | None]


@lru_cache(maxsize=1)
def load() -> dict[str, object]:
    return cast(dict[str, object], json.loads(CATALOGUE.read_text(encoding="utf-8")))


def entries() -> list[Entry]:
    return cast(list[Entry], load()["languages"])


@lru_cache(maxsize=1)
def by_tag() -> dict[str, Entry]:
    return {tag: entry for entry in entries() if (tag := entry["tag"])}


def _closeness(entry: Entry, needle: str) -> tuple[int, int]:
    names = [(entry[key] or "").casefold() for key in ("tag", "english", "native")]
    if needle in names:
        return 0, 0
    starting = [len(name) for name in names if name.startswith(needle)]
    if starting:
        return (1 if entry["tag"] in COMMON_TAGS else 2), min(starting)
    return 3, 0


def search(query: str) -> list[Entry]:
    needle = query.strip().casefold()
    if not needle:
        return []
    found = [
        entry
        for entry in entries()
        if needle in (entry["tag"] or "").casefold()
        or needle in (entry["english"] or "").casefold()
        or needle in (entry["native"] or "").casefold()
        or needle in (entry["alternate_names"] or "").casefold()
    ]
    return sorted(found, key=lambda entry: _closeness(entry, needle))


def common() -> list[Entry]:
    index = by_tag()
    return [index[tag] for tag in COMMON_TAGS if tag in index]


def direction(tag: str) -> str:
    entry = by_tag().get(tag.split("-")[0].casefold())
    return (entry.get("direction") or "ltr") if entry else "ltr"


def canonical_tag(tag: str) -> str:
    tag = tag.casefold()
    entry = by_tag().get(tag)
    return (entry.get("alias_of") or tag) if entry else tag


@lru_cache(maxsize=1)
def _name_counts() -> Counter[str]:
    return Counter(
        str(entry["english"]).casefold() for entry in entries() if not entry["alias_of"]
    )


def name(entry: Entry) -> str:
    english = entry["english"] or ""
    if _name_counts()[english.casefold()] < 2:
        return english
    if retired := entry["deprecated_year"]:
        return f"{english} · Historical registry entry ({retired})"
    other = entry["native"] or entry["alternate_names"]
    if other and other.casefold() != english.casefold():
        return f"{english} · {other.split(' · ', 1)[0]}"
    return english
