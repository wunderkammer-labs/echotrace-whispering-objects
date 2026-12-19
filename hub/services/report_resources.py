import io
import json
import re
from collections.abc import Iterable
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from unicodedata import category
from xml.etree import ElementTree

from PIL import Image

STATIC = Path(__file__).resolve().parents[1] / "dashboard" / "static"
FONTS = STATIC.parents[1] / "data" / "report_fonts"
BASE_URL = "file:///echotrace-report/"
LOGO_MAX_BYTES = 5 * 1024 * 1024
LOGO_MAX_PIXELS = 8_000_000


@dataclass(frozen=True)
class Font:
    family: str
    file: str
    coverage: tuple[tuple[int, int], ...]


@lru_cache(maxsize=1)
def fonts() -> tuple[Font, ...]:
    manifest = json.loads((FONTS / "manifest.json").read_text(encoding="utf-8"))
    return tuple(
        Font(row["family"], row["file"], tuple((low, high) for low, high in row["coverage"]))
        for row in manifest
    )


def fonts_for(text: Iterable[str], *, allow_missing: bool = False) -> list[Font]:
    wanted = {
        ord(character)
        for line in text
        for character in line
        if not character.isascii() and category(character) not in {"Cc", "Cf", "Zl", "Zp"}
    }
    selected = []
    for font in fonts():
        if not wanted:
            break
        covered = {
            point for point in wanted
            if any(lower <= point <= upper for lower, upper in font.coverage)
        }
        if covered:
            selected.append(font)
            wanted.difference_update(covered)
    if wanted and not allow_missing:
        missing = ", ".join(f"U+{point:04X}" for point in sorted(wanted)[:12])
        raise ValueError(f"The print fonts cannot render {missing}")
    return selected


def logo(path: Path) -> tuple[bytes, str]:
    with path.open("rb") as source:
        data = source.read(LOGO_MAX_BYTES + 1)
    if len(data) > LOGO_MAX_BYTES:
        raise ValueError("The museum logo is too large for the report")
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        with Image.open(io.BytesIO(data), formats=["PNG"]) as image:
            if image.width < 600 or image.width * image.height > LOGO_MAX_PIXELS:
                raise ValueError("The museum logo does not meet the print dimensions")
            image.verify()
        return data, "image/png"
    source_text = data.decode("utf-8-sig")
    if re.search(r"<!\s*(doctype|entity)", source_text, re.IGNORECASE):
        raise ValueError("The museum logo contains an unsupported SVG declaration")
    document = ElementTree.fromstring(source_text)
    if document.tag != "{http://www.w3.org/2000/svg}svg":
        raise ValueError("The museum logo has an unsupported format")
    for element in document.iter():
        tag = element.tag.rpartition("}")[2]
        if tag in {"script", "foreignObject", "image", "iframe", "animate", "set", "style"}:
            raise ValueError("The museum logo contains an unsupported SVG element")
        for key, value in element.attrib.items():
            name = key.rpartition("}")[2]
            if name.lower().startswith("on"):
                raise ValueError("The museum logo contains an unsupported SVG event")
            if name == "href" and not value.startswith("#"):
                raise ValueError("The museum logo refers to an external resource")
            if any(not url.strip(" '\"").startswith("#") for url in re.findall(
                r"url\(([^)]+)\)", value, re.IGNORECASE
            )):
                raise ValueError("The museum logo refers to an external resource")
    return data, "image/svg+xml"
