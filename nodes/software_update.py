import http.client
import logging
import os
import shutil
import time
import zipfile
from pathlib import Path
from ssl import SSLContext
from tempfile import TemporaryDirectory
from urllib.parse import urlsplit
from uuid import uuid4

from hub import __version__
from hub.services import archives, offline_runtime, releases
from hub.services.generation import Generations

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


def apply(root: Path, base: str, context: SSLContext) -> bool:
    try:
        expected = advertised(base, context)
        if not expected:
            return False
        store = Generations(root)
        with TemporaryDirectory(dir=root, prefix=".object-update-") as work:
            archive = Path(work) / "release.zip"
            download(base, context, expected, archive)

            def prepare(old: Path, candidate: Path) -> None:
                candidate.mkdir(mode=0o700)
                package = candidate / "package"
                with archive.open("rb") as stream:
                    version = releases.verify(stream, package, current=__version__)
                if version != expected:
                    raise ValueError("The object release version changed.")
                offline_runtime.prepare(package / "node", candidate / "runtime", "node", expected)
                shutil.rmtree(package)

            def check(candidate: Path) -> None:
                offline_runtime.run_candidate(
                    candidate / "runtime/bin/python", "node", expected, candidate, "check",
                )

            def trial(candidate: Path) -> None:
                if advertised(base, context) != expected:
                    raise ValueError("The exhibit must remain closed while updating an object.")
                check(candidate)

            store.activate(str(uuid4()), prepare, check, trial)
        return True
    except (OSError, ValueError, http.client.HTTPException, zipfile.BadZipFile):
        LOG.warning("The object update was deferred. Existing software is still available.")
        return False
