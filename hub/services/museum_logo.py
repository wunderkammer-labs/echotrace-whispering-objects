import io
import os
import re
import sqlite3
import time
from pathlib import Path
from tempfile import NamedTemporaryFile, TemporaryDirectory
from typing import IO
from uuid import UUID, uuid4
from xml.etree import ElementTree

from PIL import Image

from hub.db.store import mutation
from hub.services import cards, report_resources, staging, visitor_assets
from hub.services.activity import log_activity
from hub.services.assets import record_asset, write_asset
from hub.services.time import Moment
from hub.services.visits import installation

ADDRESS_ERROR = (
    "We couldn’t open that address. Check the link, or download the logo and choose the file."
)
SVG_ROOT = re.compile(
    r"(?>\s+|<\?.*?\?>|<!--.*?-->|<!doctype[^>\[]*(?>\[.*?\])?[^>]*>)*+<(?:[\w.-]+:)?svg[\s/>]",
    re.IGNORECASE | re.DOTALL,
)


class AddressError(ValueError):
    def __init__(self, message: str = ADDRESS_ERROR) -> None:
        super().__init__(message)


class UnsupportedFormat(ValueError):
    def __init__(self) -> None:
        super().__init__("File format not supported. Use SVG or PNG.")


def prepare(source: IO[bytes], work: Path) -> tuple[bytes, str]:
    if not staging.MEDIA_WORK.acquire(blocking=False):
        raise ValueError("Another file is being prepared. Try again in a moment.")
    try:
        data = source.read(report_resources.LOGO_MAX_BYTES + 1)
        if len(data) > report_resources.LOGO_MAX_BYTES:
            raise ValueError("Choose a logo of 5 MB or less.")
        return _validate(data, work)
    finally:
        staging.MEDIA_WORK.release()


def _validate(data: bytes, work: Path) -> tuple[bytes, str]:
    png = data.startswith(b"\x89PNG\r\n\x1a\n")
    if not png:
        try:
            text = data.decode("utf-8-sig")
        except UnicodeError as error:
            raise UnsupportedFormat from error
        if SVG_ROOT.match(text) is None:
            raise UnsupportedFormat
    try:
        with TemporaryDirectory(dir=work, prefix=".logo-") as temporary:
            path = Path(temporary) / "logo"
            path.write_bytes(data)
            _, media = report_resources.logo(path)
            visitor_assets.converted_logo(path, visitor_assets.BLACK)
    except ElementTree.ParseError as error:
        raise UnsupportedFormat from error
    except ValueError as error:
        message = str(error)
        if "print dimensions" in message:
            raise ValueError(
                "This image is too small to print clearly."
                " Use one at least 600 pixels wide, or an SVG."
            ) from error
        if "unsupported format" in message:
            raise UnsupportedFormat from error
        raise
    except (OSError, UnicodeError, Image.DecompressionBombError) as error:
        raise ValueError("The hub couldn’t read this logo.") from error
    if png:
        return data, media
    document = ElementTree.fromstring(data.decode("utf-8-sig"))
    for element in document.iter():
        if any("\\" in value or "@" in value for key, value in element.attrib.items()
               if key.rpartition("}")[2] == "style"):
            raise ValueError("The SVG uses unsupported styles.")
    return ElementTree.tostring(document, encoding="utf-8"), media


def _staging_directory(work: Path) -> Path:
    directory = work / ".logo-staging"
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    return directory


def _sweep_staging(directory: Path) -> None:
    cutoff = time.time() - 1800
    try:
        for item in directory.iterdir():
            if item.is_file() and item.stat().st_mtime < cutoff:
                item.unlink(missing_ok=True)
    except OSError:
        pass


def stage_prepared(work: Path, prepared: tuple[bytes, str], name: str, now_ms: int) -> str:
    directory = _staging_directory(work)
    _sweep_staging(directory)
    token = uuid4().hex
    data, media = prepared
    with NamedTemporaryFile(dir=directory, prefix=f"{token}-", delete=False) as handle:
        temporary = Path(handle.name)
        try:
            os.fchmod(handle.fileno(), 0o600)
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
            os.replace(temporary, directory / f"{token}.logo")
        finally:
            temporary.unlink(missing_ok=True)
    for suffix, value in ((".media", media), (".name", name), (".created", str(now_ms))):
        path = directory / f"{token}{suffix}"
        path.write_text(value, encoding="utf-8")
        path.chmod(0o600)
    return token


def load_prepared(work: Path, token: str, now_ms: int) -> tuple[bytes, str, str]:
    try:
        if str(UUID(token)).replace("-", "") != token:
            raise ValueError
    except ValueError:
        raise ValueError("Choose a logo file.") from None
    directory = _staging_directory(work)
    path = directory / f"{token}.logo"
    try:
        created = int((directory / f"{token}.created").read_text(encoding="utf-8"))
        if not 0 <= now_ms - created <= 1_800_000:
            raise FileNotFoundError
        data = path.read_bytes()
        media = (directory / f"{token}.media").read_text(encoding="utf-8")
        name = (directory / f"{token}.name").read_text(encoding="utf-8")
    except (FileNotFoundError, OSError, ValueError):
        raise ValueError("Choose a logo file.") from None
    return data, media, name


def discard_prepared(work: Path, token: str) -> None:
    try:
        if str(UUID(token)).replace("-", "") != token:
            return
    except ValueError:
        return
    directory = _staging_directory(work)
    for suffix in (".logo", ".media", ".name", ".created"):
        (directory / f"{token}{suffix}").unlink(missing_ok=True)


def change(
    db: sqlite3.Connection, directory: Path, logo: tuple[bytes, str] | None,
    actor: str, now: Moment, name: str | None = None,
) -> bool:
    with mutation(db):
        state = installation(db)
        old = state["logo_digest"]
        old_name = state["logo_name"] if "logo_name" in state.keys() else None
        digest = None
        clean_name = None
        if logo is not None:
            data, media = logo
            digest, length = write_asset(
                directory, io.BytesIO(data), report_resources.LOGO_MAX_BYTES,
            )
            record_asset(db, digest, length, media, now.wall_ms)
            clean_name = (name or "logo").strip()[:120] or "logo"
        if old == digest and old_name == clean_name:
            return False
        db.execute(
            "UPDATE installation SET logo_digest=?, logo_name=? WHERE id=1",
            (digest, clean_name),
        )
        cards.sync_reminder(db, now)
        if old and old != digest:
            staging.release_asset(db, directory, old)
        log_activity(db, now.wall_ms, "logo_saved" if digest else "logo_removed", actor_id=actor)
    return True
