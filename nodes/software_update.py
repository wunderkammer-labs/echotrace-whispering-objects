import http.client
import json
import logging
import os
import time
import zipfile
from pathlib import Path
from ssl import SSLContext
from urllib.parse import urlsplit
from uuid import uuid4

from hub import __version__
from hub.services import archives, releases

LOG = logging.getLogger(__name__)


def _http(base: str, context: SSLContext) -> http.client.HTTPSConnection:
    address = urlsplit(base)
    if address.scheme != "https" or address.hostname != "echotrace.local" or (
        address.path or address.query or address.fragment or address.username or address.password
    ):
        raise ValueError("Object updates require the local hub’s HTTPS listener.")
    return http.client.HTTPSConnection(address.hostname, address.port, context=context, timeout=8)


def advertised(base: str, context: SSLContext) -> str:
    connection = _http(base, context)
    try:
        connection.request("HEAD", f"/node/v1/software/{__version__}")
        response = connection.getresponse()
        version = response.getheader("X-Echotrace-Release", "")
        if response.status == 200 and releases.VERSION.fullmatch(version):
            return version
        return ""
    finally:
        connection.close()


def download(base: str, context: SSLContext, version: str, target: Path) -> None:
    connection = _http(base, context)
    try:
        connection.request("GET", f"/node/v1/software/{__version__}")
        response = connection.getresponse()
        if response.status != 200 or response.getheader("X-Echotrace-Release") != version:
            raise archives.ArchiveError("The hub’s release changed or the exhibit opened.")
        total, deadline = 0, time.monotonic() + 300
        with target.open("xb") as file:
            while data := response.read(archives.CHUNK_BYTES):
                total += len(data)
                if total > releases.MAX_BYTES or time.monotonic() >= deadline:
                    raise archives.ArchiveError("The object update download exceeded its limits.")
                file.write(data)
            file.flush()
            os.fsync(file.fileno())
    finally:
        connection.close()


RETRY_MS = 120_000
MAX_RETRY_MS = 3_600_000
PENDING = "release.zip"
FAILURE = "last-failure.json"


def update_directory(root: Path) -> Path:
    return root / "node-update"


def retry_after(root: Path, expected: str) -> int:
    try:
        failure = json.loads((update_directory(root) / FAILURE).read_text())
        count = int(failure["count"]) if failure.get("version") == expected else 0
    except (OSError, ValueError, KeyError, TypeError):
        count = 0
    delay: int = min(RETRY_MS * 2 ** min(count, 10), MAX_RETRY_MS)
    return delay


def request(root: Path, base: str, context: SSLContext) -> int:
    try:
        expected = advertised(base, context)
        if not expected:
            return RETRY_MS
        directory = update_directory(root)
        pending = directory / PENDING
        if pending.exists():
            return RETRY_MS
        delay = retry_after(root, expected)
        directory.mkdir(mode=0o2770, exist_ok=True)
        partial = directory / f".{uuid4()}.part"
        try:
            download(base, context, expected, partial)
            os.replace(partial, pending)
        finally:
            partial.unlink(missing_ok=True)
        return delay
    except (OSError, ValueError, http.client.HTTPException, zipfile.BadZipFile):
        LOG.warning(
            "The object update was deferred. Existing software is still available.",
            exc_info=True,
        )
        return RETRY_MS
