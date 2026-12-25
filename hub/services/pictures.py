import http.client
import io
import os
import shutil
import socket
import sqlite3
import ssl
import subprocess
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from ipaddress import IPv6Address, ip_address, ip_network
from pathlib import Path
from threading import BoundedSemaphore
from typing import IO
from urllib.parse import unquote, urljoin, urlsplit

from PIL import Image, ImageOps

from hub.db.store import mutation
from hub.services import staging
from hub.services.assets import record_asset, write_asset
from hub.services.time import Moment

PICTURE_SIZE_LIMIT = 25 * 1024 * 1024
PICTURE_PIXEL_LIMIT = 40_000_000
PICTURE_MIN_SHORT_EDGE = 1200
PICTURE_PHONE_LONG_EDGE = 1600
PICTURE_MEDIA = {"JPEG": "image/jpeg", "PNG": "image/png"}
SIGNATURES = {"JPEG": b"\xff\xd8\xff", "PNG": b"\x89PNG\r\n\x1a\n"}
PNG_DISK_CACHE_PIXELS = 8_000_000


class PictureError(ValueError):
    pass


@dataclass
class Picture:
    name: str | None
    media: str
    width: int
    height: int
    full: bytes
    phone: bytes


def _format(data: bytes) -> str:
    for name, signature in SIGNATURES.items():
        if data.startswith(signature):
            return name
    raise PictureError("File format not supported. Use JPEG or PNG.")


def _disk_backed_png(data: bytes) -> tuple[bytes, tuple[int, int]]:
    magick = shutil.which("magick") or shutil.which("convert")
    if magick is None:
        raise PictureError("Large PNG processing is unavailable on this hub.")
    with tempfile.TemporaryDirectory(prefix="echotrace-picture-") as directory:
        source = Path(directory) / "source.png"
        target = Path(directory) / "phone.png"
        source.write_bytes(data)
        try:
            subprocess.run(
                [magick, "-limit", "memory", "16MiB", "-limit", "map", "0",
                 "-limit", "disk", "2GiB", "-limit", "thread", "1", "-limit", "time", "30",
                 f"png:{source}[0]", "-auto-orient", "-strip", "-filter", "Lanczos",
                 "-resize", f"{PICTURE_PHONE_LONG_EDGE}x{PICTURE_PHONE_LONG_EDGE}>",
                 f"png:{target}"],
                env={**os.environ, "MAGICK_TEMPORARY_PATH": directory},
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True, timeout=35,
            )
        except subprocess.TimeoutExpired:
            raise PictureError("This picture took too long to prepare. Try again.") from None
        except (OSError, subprocess.CalledProcessError):
            raise PictureError(
                "The hub couldn’t prepare this PNG. Check the file and try again."
            ) from None
        with Image.open(target) as phone:
            return target.read_bytes(), phone.size


def inspect_picture(source: IO[bytes], name: str | None) -> Picture:
    if not staging.MEDIA_WORK.acquire(blocking=False):
        raise PictureError("Another file is being prepared. Try again in a moment.")
    try:
        return _inspect_picture(source, name)
    finally:
        staging.MEDIA_WORK.release()


def _inspect_picture(source: IO[bytes], name: str | None) -> Picture:
    data = source.read(PICTURE_SIZE_LIMIT + 1)
    if len(data) > PICTURE_SIZE_LIMIT:
        raise PictureError("This picture is larger than 25 MB.")
    kind = _format(data)
    try:
        with Image.open(io.BytesIO(data)) as opened:
            if opened.format != kind:
                raise PictureError("This file is not a real JPEG or PNG picture.")
            width, height = opened.size
            if width * height > PICTURE_PIXEL_LIMIT:
                raise PictureError("This picture is larger than 40 megapixels.")
            if min(width, height) < PICTURE_MIN_SHORT_EDGE:
                raise PictureError(
                    "This picture is too small for visitors’ phones. "
                    "Use one at least 1,200 pixels on its short side."
                )
            if kind == "PNG" and width * height > PNG_DISK_CACHE_PIXELS:
                phone, (phone_width, phone_height) = _disk_backed_png(data)
                if (width > height and phone_width < phone_height
                        or width < height and phone_width > phone_height):
                    width, height = height, width
                return Picture(name, PICTURE_MEDIA[kind], width, height, data, phone)
            orientation = opened.getexif().get(274, 1)
            if orientation in (5, 6, 7, 8):
                width, height = height, width
            long_edge = max(width, height)
            phone = data
            if long_edge > PICTURE_PHONE_LONG_EDGE:
                scale = PICTURE_PHONE_LONG_EDGE / long_edge
                size = (round(width * scale), round(height * scale))
                if kind == "JPEG":
                    requested = size[::-1] if orientation in (5, 6, 7, 8) else size
                    opened.draft(opened.mode, requested)
                ImageOps.exif_transpose(opened, in_place=True)
                resized = opened.resize(size, Image.Resampling.LANCZOS)
                buffer = io.BytesIO()
                resized.save(buffer, kind)
                phone = buffer.getvalue()
            else:
                opened.load()
    except PictureError:
        raise
    except (OSError, SyntaxError, ValueError, Image.DecompressionBombError):
        raise PictureError("This file is not a real JPEG or PNG picture.") from None
    return Picture(name, PICTURE_MEDIA[kind], width, height, data, phone)


def _write(root: Path, db: sqlite3.Connection, data: bytes, media: str, now: Moment) -> str:
    digest, size = write_asset(root / "assets", io.BytesIO(data), PICTURE_SIZE_LIMIT)
    record_asset(db, digest, size, media, now.wall_ms)
    return digest


def store_phone(db: sqlite3.Connection, root: Path, picture: Picture, now: Moment) -> str:
    return _write(root, db, picture.phone, picture.media, now)


def attach_picture(
    db: sqlite3.Connection, root: Path, object_id: str, digest: str, phone_digest: str,
    description: str, width: int, height: int, name: str | None,
) -> None:
    with mutation(db):
        old = db.execute(
            "SELECT asset_digest, phone_digest FROM object_picture WHERE object_id=?", (object_id,),
        ).fetchone()
        db.execute(
            "INSERT INTO object_picture (object_id, asset_digest, description, width_px,"
            " height_px, phone_digest, name) VALUES (?, ?, ?, ?, ?, ?, ?)"
            " ON CONFLICT(object_id) DO UPDATE SET asset_digest=excluded.asset_digest,"
            " description=excluded.description, width_px=excluded.width_px,"
            " height_px=excluded.height_px, phone_digest=excluded.phone_digest,"
            " name=excluded.name",
            (object_id, digest, description, width, height, phone_digest, name),
        )
    if old:
        for previous in old:
            if previous not in (digest, phone_digest):
                staging.release_asset(db, root / "assets", previous)


def remove_picture(db: sqlite3.Connection, root: Path, object_id: str) -> None:
    with mutation(db):
        old = db.execute(
            "SELECT asset_digest, phone_digest FROM object_picture WHERE object_id=?",
            (object_id,),
        ).fetchone()
        db.execute("DELETE FROM object_picture WHERE object_id=?", (object_id,))
    if old:
        for digest in (old["asset_digest"], old["phone_digest"]):
            staging.release_asset(db, root / "assets", digest)


IMPORT_CONNECT_TIMEOUT = 5
IMPORT_TOTAL_TIMEOUT = 30
IMPORT_MAX_REDIRECTS = 3
ADDRESS_ERROR = (
    "We couldn’t open that address. Check the link, or download the picture and choose the file."
)


PRIVATE_COLLECTION_NETWORKS = tuple(
    ip_network(network) for network in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "fc00::/7")
)


def _pinned_address(host: str, port: int, allowed: frozenset[str]) -> str:
    try:
        infos = socket.getaddrinfo(host, port, 0, socket.SOCK_STREAM)
    except socket.gaierror:
        raise PictureError(ADDRESS_ERROR) from None
    pinned: str | None = None
    for info in infos:
        host_address = str(info[4][0])
        address = ip_address(host_address)
        if isinstance(address, IPv6Address) and address.ipv4_mapped is not None:
            address = address.ipv4_mapped
        permitted_collection = host in allowed and any(
            address in network for network in PRIVATE_COLLECTION_NETWORKS
        )
        if address.is_multicast or (not address.is_global and not permitted_collection):
            raise PictureError(ADDRESS_ERROR)
        if pinned is None:
            pinned = host_address
    if pinned is None:
        raise PictureError(ADDRESS_ERROR)
    return pinned


class _PinnedHTTPS(http.client.HTTPSConnection):
    def __init__(self, address: str, port: int, timeout: float, server_hostname: str) -> None:
        super().__init__(address, port, timeout=timeout)
        self._server_hostname = server_hostname

    def connect(self) -> None:
        raw = socket.create_connection((self.host, self.port), self.timeout)
        self.sock = ssl.create_default_context().wrap_socket(
            raw, server_hostname=self._server_hostname
        )


def _fetch(
    url: str, allowed: frozenset[str], deadline: float
) -> tuple[int, bytes, str | None]:
    parsed = urlsplit(url)
    if (
        parsed.scheme not in ("http", "https")
        or not parsed.hostname
        or parsed.username
        or parsed.password
    ):
        raise PictureError(ADDRESS_ERROR)
    secure = parsed.scheme == "https"
    port = parsed.port or (443 if secure else 80)
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        raise PictureError(ADDRESS_ERROR)
    address = _pinned_address(parsed.hostname, port, allowed)
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        raise PictureError(ADDRESS_ERROR)
    timeout = min(IMPORT_CONNECT_TIMEOUT, remaining)
    connection: http.client.HTTPConnection = (
        _PinnedHTTPS(address, port, timeout, parsed.hostname)
        if secure
        else http.client.HTTPConnection(address, port, timeout=timeout)
    )
    try:
        path = parsed.path or "/"
        if parsed.query:
            path = f"{path}?{parsed.query}"
        connection.putrequest("GET", path, skip_host=True, skip_accept_encoding=True)
        connection.putheader("Host", parsed.netloc)
        connection.putheader("Accept", "image/svg+xml, image/png, image/jpeg")
        connection.putheader("User-Agent", "echotrace/1.0")
        connection.endheaders()
        response = connection.getresponse()
        status = response.status
        location = response.getheader("Location")
        payload = bytearray()
        if status == 200:
            while len(payload) <= PICTURE_SIZE_LIMIT:
                if time.monotonic() >= deadline:
                    raise PictureError(ADDRESS_ERROR)
                chunk = response.read1(min(128 * 1024, PICTURE_SIZE_LIMIT + 1 - len(payload)))
                if not chunk:
                    break
                payload.extend(chunk)
        data = bytes(payload)
    except (OSError, ValueError, http.client.HTTPException):
        raise PictureError(ADDRESS_ERROR) from None
    finally:
        connection.close()
    return status, data, location


IMPORT_WORKER = ThreadPoolExecutor(max_workers=1)
IMPORT_SLOT = BoundedSemaphore(1)


def open_picture_url(url: str, allowed: frozenset[str]) -> tuple[bytes, str | None]:
    if not IMPORT_SLOT.acquire(blocking=False):
        raise PictureError("Another picture is being imported. Try again in a moment.")
    deadline = time.monotonic() + IMPORT_TOTAL_TIMEOUT
    task = IMPORT_WORKER.submit(_read_picture_url, url, allowed, deadline)
    task.add_done_callback(lambda _result: IMPORT_SLOT.release())
    try:
        return task.result(timeout=IMPORT_TOTAL_TIMEOUT)
    except TimeoutError:
        raise PictureError(ADDRESS_ERROR) from None


def _read_picture_url(
    url: str, allowed: frozenset[str], deadline: float
) -> tuple[bytes, str | None]:
    current = url
    for _ in range(IMPORT_MAX_REDIRECTS + 1):
        status, data, location = _fetch(current, allowed, deadline)
        if status in (301, 302, 303, 307, 308):
            if not location or time.monotonic() >= deadline:
                raise PictureError(ADDRESS_ERROR)
            current = urljoin(current, location)
            continue
        if status != 200:
            raise PictureError(ADDRESS_ERROR)
        if len(data) > PICTURE_SIZE_LIMIT:
            raise PictureError("This picture is larger than 25 MB.")
        name = unquote(urlsplit(current).path.rsplit("/", 1)[-1]) or None
        return data, name
    raise PictureError(ADDRESS_ERROR)
