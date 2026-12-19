import http.client
import os
import time
from pathlib import Path
from urllib.parse import urlsplit

from hub.services import archives, releases

HOSTS = {"github.com", "release-assets.githubusercontent.com", "objects.githubusercontent.com"}


def acquire(version: str, target: Path) -> None:
    if not releases.VERSION.fullmatch(version):
        raise archives.ArchiveError("The release version is invalid.")
    url = f"{releases.REPOSITORY}/releases/download/v{version}/echotrace-{version}.zip"
    staged = target.with_suffix(".partial")
    deadline = time.monotonic() + 300
    try:
        for _ in range(4):
            address = urlsplit(url)
            host = address.hostname
            if (
                host is None or host not in HOSTS or address.scheme != "https"
                or address.port not in (None, 443) or address.username or address.password
            ):
                raise archives.ArchiveError("The release host is not trusted.")
            path = address.path + (f"?{address.query}" if address.query else "")
            connection = http.client.HTTPSConnection(host, timeout=8)
            try:
                connection.request("GET", path, headers={"User-Agent": "echotrace"})
                response = connection.getresponse()
                if response.status in {301, 302, 303, 307, 308}:
                    url = response.getheader("Location", "")
                    continue
                if response.status != 200:
                    raise archives.ArchiveError("The release file could not be downloaded.")
                staged.unlink(missing_ok=True)
                with staged.open("xb") as output:
                    total = 0
                    while chunk := response.read(archives.CHUNK_BYTES):
                        total += len(chunk)
                        if total > releases.MAX_BYTES or time.monotonic() >= deadline:
                            raise archives.ArchiveError("The release download exceeded its limits.")
                        output.write(chunk)
                    output.flush()
                    os.fsync(output.fileno())
                staged.replace(target)
                return
            finally:
                connection.close()
        raise archives.ArchiveError("The release could not be found.")
    except http.client.HTTPException as error:
        raise archives.ArchiveError("The release file could not be downloaded.") from error
    finally:
        staged.unlink(missing_ok=True)
