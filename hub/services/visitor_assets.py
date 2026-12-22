import io
import re
from functools import lru_cache
from pathlib import Path
from xml.etree import ElementTree

from PIL import Image

from hub.services import report_resources

OFF_WHITE = "#FCF5EC"
BLACK = "#000000"
SVG_NAMESPACE = "http://www.w3.org/2000/svg"
SVG_TAGS = {
    "svg", "g", "defs", "desc", "title", "metadata", "symbol", "use", "switch", "view",
    "path", "circle", "ellipse", "rect", "polygon", "polyline", "line", "text", "tspan",
    "textPath", "clipPath", "mask", "pattern", "marker", "linearGradient", "radialGradient",
    "stop", "filter", "feBlend", "feColorMatrix", "feComponentTransfer", "feComposite",
    "feConvolveMatrix", "feDiffuseLighting", "feDisplacementMap", "feDistantLight",
    "feDropShadow", "feFlood", "feFuncA", "feFuncB", "feFuncG", "feFuncR", "feGaussianBlur",
    "feImage", "feMerge", "feMergeNode", "feMorphology", "feOffset", "fePointLight",
    "feSpecularLighting", "feSpotLight", "feTile", "feTurbulence", "a",
}
PAINT_ATTRIBUTES = {
    "fill", "stroke", "stop-color", "color", "flood-color", "lighting-color",
}
SHAPE_TAGS = {"path", "circle", "ellipse", "rect", "polygon", "polyline", "line", "text"}
FONT_FAMILIES = {
    "NotoSans": "Noto Sans",
    "NotoSansArabic": "Noto Sans Arabic",
    "NotoSansDevanagari": "Noto Sans Devanagari",
    "NotoSansEgyptianHieroglyphs": "Noto Sans Egyptian Hieroglyphs",
    "NotoSansHebrew": "Noto Sans Hebrew",
    "NotoSansJP": "Noto Sans JP",
    "NotoSansKR": "Noto Sans KR",
    "NotoSansOldItalic": "Noto Sans Old Italic",
    "NotoSansSC": "Noto Sans SC",
    "NotoSansSymbols2": "Noto Sans Symbols 2",
    "NotoSansThai": "Noto Sans Thai",
}
LATIN_FONTS = (
    (
        "league-gothic.woff2",
        report_resources.STATIC / "fonts" / "league-gothic.woff2",
        "font/woff2",
        "League Gothic",
        "400",
    ),
    (
        "libre-franklin-variable.woff2",
        report_resources.STATIC / "fonts" / "libre-franklin-variable.woff2",
        "font/woff2",
        "Libre Franklin",
        "100 900",
    ),
    (
        "spline-sans-mono-variable.woff2",
        report_resources.STATIC / "fonts" / "spline-sans-mono-variable.woff2",
        "font/woff2",
        "Spline Sans Mono",
        "300 700",
    ),
)


def css_family(name: str) -> str:
    return FONT_FAMILIES.get(name, name)


def fallback_logo_path() -> Path:
    return report_resources.STATIC / "icons" / "logo-light.svg"


def public_font_file(name: str) -> tuple[Path, str] | None:
    for filename, path, media, _, _ in LATIN_FONTS:
        if name == filename and path.is_file():
            return path, media
    for font in report_resources.fonts():
        if name == font.file:
            path = report_resources.FONTS / font.file
            if path.is_file():
                return path, "font/ttf"
    return None


def fonts_for_public(texts: list[str]) -> list[report_resources.Font]:
    return report_resources.fonts_for(texts, allow_missing=True)


def font_faces_css(fonts: list[report_resources.Font], prefix: str = "/visit/fonts") -> str:
    faces = [
        f'@font-face{{font-family:"{family}";font-style:normal;font-weight:{weight};'
        f'font-display:swap;src:url("{prefix}/{filename}") format("woff2");}}'
        for filename, _, _, family, weight in LATIN_FONTS
    ]
    for font in fonts:
        faces.append(
            f'@font-face{{font-family:"{css_family(font.family)}";font-style:normal;'
            f'font-weight:100 900;font-display:swap;'
            f'src:url("{prefix}/{font.file}") format("truetype");}}'
        )
    return "".join(faces)


def font_stack(fonts: list[report_resources.Font]) -> str:
    families = ["Libre Franklin"]
    for font in fonts:
        family = css_family(font.family)
        if family not in families:
            families.append(family)
    return ", ".join(f'"{family}"' for family in families) + ", sans-serif"


def display_font_stack(fonts: list[report_resources.Font], latin: bool) -> str:
    selected = [css_family(font.family) for font in fonts]
    families = ["League Gothic", "Libre Franklin", *selected] if latin else [
        *selected, "Libre Franklin"
    ]
    families.append("Noto Sans")
    unique = list(dict.fromkeys(families))
    return ", ".join(f'"{family}"' for family in unique) + ", sans-serif"


def _rgb(hex_colour: str) -> tuple[int, int, int]:
    value = hex_colour.lstrip("#")
    if not re.fullmatch(r"[0-9a-fA-F]{6}", value):
        raise ValueError("Unsupported ink colour")
    return int(value[0:2], 16), int(value[2:4], 16), int(value[4:6], 16)


def _convert_svg(data: bytes, ink: str) -> bytes:
    source_text = data.decode("utf-8-sig")
    document = ElementTree.fromstring(source_text)
    for element in document.iter():
        tag = element.tag.rpartition("}")[2]
        if tag not in SVG_TAGS:
            raise ValueError("The museum logo contains an unsupported SVG element")
        for key in list(element.attrib):
            name = key.rpartition("}")[2]
            if name == "style":
                del element.attrib[key]
            elif name in PAINT_ATTRIBUTES:
                value = element.attrib[key].strip()
                if value.lower() not in {"none", "transparent"}:
                    element.attrib[key] = ink
        local_name = element.tag.rpartition("}")[2]
        if local_name in SHAPE_TAGS and not any(
            key.rpartition("}")[2] in {"fill", "stroke"} for key in element.attrib
        ):
            element.attrib["fill"] = ink
    ElementTree.register_namespace("", SVG_NAMESPACE)
    return bytes(ElementTree.tostring(document, encoding="utf-8", xml_declaration=False))


def _convert_png(data: bytes, ink: str) -> bytes:
    red, green, blue = _rgb(ink)
    with Image.open(io.BytesIO(data), formats=["PNG"]) as opened:
        opened.load()
        rgba = opened.convert("RGBA")
        alpha = rgba.getchannel("A")
        if alpha.getextrema()[0] == 255:
            raise ValueError("The museum logo needs a transparent background")
        colour = Image.new("RGB", rgba.size, (red, green, blue))
        result = Image.merge("RGBA", (*colour.split(), alpha))
        output = io.BytesIO()
        result.save(output, "PNG")
        return output.getvalue()


@lru_cache(maxsize=32)
def _converted_logo(path: str, mtime_ns: int, size: int, ink: str) -> tuple[bytes, str]:
    del mtime_ns, size
    source = Path(path)
    data, media = report_resources.logo(source)
    if media == "image/svg+xml":
        return _convert_svg(data, ink), media
    return _convert_png(data, ink), media


def converted_logo(path: Path, ink: str) -> tuple[bytes, str]:
    stat = path.stat()
    return _converted_logo(str(path), stat.st_mtime_ns, stat.st_size, ink)
