import json
from uuid import uuid4

from shared.mqtt_topics import fields, identifier, integer

SNAPSHOT_KEYS = ("manifest", "eligible_visits")
PAGE_SIZE = 24 * 1024
PAGE_LIMIT = 128


def pages(snapshot: dict[str, object]) -> list[dict[str, object]]:
    common = {key: value for key, value in snapshot.items() if key not in SNAPSHOT_KEYS}
    identity = str(uuid4())
    segments: list[dict[str, list[object]]] = [{key: [] for key in SNAPSHOT_KEYS}]
    in_page = 0
    for key in SNAPSHOT_KEYS:
        rows = snapshot[key]
        if not isinstance(rows, list):
            raise ValueError("Snapshot rows must be a list")
        for row in rows:
            size = len(json.dumps(row, separators=(",", ":")).encode()) + 1
            if size > PAGE_SIZE:
                raise ValueError("One snapshot entry exceeds the page limit")
            if in_page + size > PAGE_SIZE:
                segments.append({name: [] for name in SNAPSHOT_KEYS})
                in_page = 0
            segments[-1][key].append(row)
            in_page += size
    if len(segments) > PAGE_LIMIT:
        raise ValueError("Snapshot exceeds the page limit")
    return [
        {"snapshot_id": identity, "index": i, "total": len(segments), "common": common, **part}
        for i, part in enumerate(segments)
    ]


class SnapshotReader:
    def __init__(self) -> None:
        self.active: str | None = None
        self.next_index = 0
        self.total = 0
        self.common: dict[str, object] = {}
        self.items: dict[str, list[object]] = {}

    def accept(self, page: dict[str, object]) -> dict[str, object] | None:
        identity = identifier(page.get("snapshot_id"))
        index = integer(page.get("index"), maximum=PAGE_LIMIT - 1)
        total = integer(page.get("total"), minimum=1, maximum=PAGE_LIMIT)
        common = fields(page.get("common"))
        if index == 0:
            self.active, self.next_index, self.total = identity, 0, total
            self.common = common
            self.items = {key: [] for key in SNAPSHOT_KEYS}
        if (self.active, self.next_index, self.total, self.common) != (
            identity,
            index,
            total,
            common,
        ) or index >= total:
            raise ValueError("Unexpected snapshot page")
        for key in SNAPSHOT_KEYS:
            fragment = page.get(key)
            if not isinstance(fragment, list):
                raise ValueError("Invalid page fragment")
            self.items[key].extend(fragment)
        self.next_index += 1
        if self.next_index == total:
            self.active = None
            return {**common, **self.items}
        return None
