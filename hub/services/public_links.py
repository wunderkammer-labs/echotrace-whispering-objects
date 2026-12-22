import re
import sqlite3
import unicodedata

SHORT_LINK = re.compile(r"^[a-z0-9](?:[a-z0-9-]{0,46}[a-z0-9])?$")
LONGEST = 40
RESERVED = frozenset({"visit", "node"})
FALLBACK = "object"


def readable_name(name: str) -> str:
    joined = re.sub(r"['’]", "", name)
    plain = unicodedata.normalize("NFKD", joined).encode("ascii", "ignore").decode().lower()
    link = ""
    for word in re.findall(r"[a-z0-9]+", plain):
        longer = f"{link}-{word}" if link else word
        if len(longer) > LONGEST:
            break
        link = longer
    return link or FALLBACK


def _taken(db: sqlite3.Connection, link: str) -> bool:
    return link in RESERVED or db.execute(
        "SELECT 1 FROM object WHERE public_id=? UNION ALL"
        " SELECT 1 FROM retired_link WHERE public_id=?",
        (link, link),
    ).fetchone() is not None


def new_public_id(db: sqlite3.Connection, name: str) -> str:
    base = readable_name(name)
    link, number = base, 1
    while _taken(db, link):
        number += 1
        link = f"{base[:LONGEST - len(str(number)) - 1].rstrip('-')}-{number}"
    return link
