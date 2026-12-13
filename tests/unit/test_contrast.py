import math
import re
from pathlib import Path

import pytest

TOKENS = Path(__file__).resolve().parents[2] / "hub/dashboard/static/css/design-tokens.css"

SPEC_PAIRS = {
    ("color-danger-700", "color-danger-100"): 6.6,
    ("color-neutral-0", "color-vermilion-600"): 4.96,
}

AA_PAIRS = (
    ("color-neutral-900", "color-neutral-0"),
    ("color-neutral-600", "color-neutral-50"),
    ("color-success-700", "color-success-100"),
    ("color-warning-700", "color-warning-100"),
    ("color-vermilion-800", "color-vermilion-100"),
    ("color-neutral-900", "color-neutral-100"),
)


def _tokens() -> dict[str, tuple[int, int, int]]:
    css = TOKENS.read_text()
    found: dict[str, tuple[int, int, int]] = {}
    for name, body in re.findall(r"--(color-[a-z0-9-]+):\s*rgb\(([^)]*)\)", css):
        parts = [round(float(value)) for value in re.findall(r"[\d.]+", body)[:3]]
        found[name] = (parts[0], parts[1], parts[2])
    return found


def _luminance(rgb: tuple[int, int, int]) -> float:
    def channel(value: int) -> float:
        scaled = value / 255
        if scaled <= 0.04045:
            return scaled / 12.92
        return math.pow((scaled + 0.055) / 1.055, 2.4)

    red, green, blue = (channel(value) for value in rgb)
    return 0.2126 * red + 0.7152 * green + 0.0722 * blue


def _ratio(tokens: dict[str, tuple[int, int, int]], pair: tuple[str, str]) -> float:
    first = _luminance(tokens[pair[0]])
    second = _luminance(tokens[pair[1]])
    high, low = max(first, second), min(first, second)
    return (high + 0.05) / (low + 0.05)


def test_spec_pairs_match_the_approved_numbers() -> None:
    tokens = _tokens()
    for pair, approved in SPEC_PAIRS.items():
        assert _ratio(tokens, pair) == pytest.approx(approved, abs=0.05), pair


def test_status_pairs_keep_aa_contrast() -> None:
    tokens = _tokens()
    for pair in AA_PAIRS:
        assert _ratio(tokens, pair) >= 4.5, pair


SHELL_TEXT_PAIRS = (
    ("color-text-primary", "color-bg-canvas"),
    ("color-text-primary", "color-bg-surface"),
    ("color-text-primary", "color-bg-sidebar"),
    ("color-text-secondary", "color-bg-sidebar"),
    ("color-text-secondary", "color-bg-canvas"),
    ("color-text-brand-strong", "color-bg-brand-subtle"),
    ("color-status-success", "color-bg-success-subtle"),
    ("color-status-warning", "color-bg-warning-subtle"),
    ("color-status-danger", "color-bg-danger-subtle"),
    ("color-text-on-brand", "color-action-primary"),
)

SHELL_EDGE_PAIRS = (
    ("color-border-focus", "color-bg-canvas"),
    ("color-border-focus", "color-bg-sidebar"),
)


def _block(css: str, selector: str) -> dict[str, str]:
    start = css.index(selector + " {")
    end = css.index("}", start)
    body = css[start:end]
    return dict(re.findall(r"--([a-z0-9-]+):\s*([^;]+);", body))


def _theme(name: str) -> dict[str, tuple[int, int, int]]:
    css = TOKENS.read_text()
    values = {**_block(css, ":root"), **_block(css, f'[data-staff-theme="{name}"]')}

    def resolve(value: str) -> tuple[int, int, int]:
        reference = re.fullmatch(r"var\(--([a-z0-9-]+)\)", value.strip())
        if reference:
            return resolve(values[reference.group(1)])
        parts = [round(float(part)) for part in re.findall(r"[\d.]+", value)[:3]]
        return parts[0], parts[1], parts[2]

    return {key: resolve(value) for key, value in values.items() if key.startswith("color-")}


@pytest.mark.parametrize("theme", ["default", "high-contrast"])
def test_shell_text_keeps_aa_contrast_in_both_themes(theme: str) -> None:
    tokens = _theme(theme)
    for pair in SHELL_TEXT_PAIRS:
        assert _ratio(tokens, pair) >= 4.5, (theme, pair, _ratio(tokens, pair))


@pytest.mark.parametrize("theme", ["default", "high-contrast"])
def test_shell_focus_rings_stand_out_in_both_themes(theme: str) -> None:
    tokens = _theme(theme)
    for pair in SHELL_EDGE_PAIRS:
        assert _ratio(tokens, pair) >= 3, (theme, pair, _ratio(tokens, pair))


COMPONENT_TEXT_PAIRS = (
    ("color-text-secondary", "color-bg-surface"),
    ("color-text-primary", "color-bg-muted"),
    ("color-text-secondary", "color-bg-muted"),
    ("color-text-brand", "color-bg-surface"),
    ("color-action-primary-hover", "color-bg-brand-faint"),
    ("color-text-on-brand", "color-status-danger"),
    ("color-text-on-brand", "color-action-danger-hover"),
    ("color-text-on-brand", "color-action-primary-hover"),
    ("color-status-danger", "color-bg-surface"),
    ("color-status-warning", "color-bg-surface"),
    ("color-status-success", "color-bg-surface"),
    ("color-text-placeholder", "color-bg-surface"),
    ("color-text-brand-strong", "color-bg-brand-subtle"),
)

COMPONENT_EDGE_PAIRS = (
    ("color-border-input", "color-bg-surface"),
    ("color-action-primary", "color-bg-surface"),
    ("color-border-focus", "color-bg-surface"),
)


@pytest.mark.parametrize("theme", ["default", "high-contrast"])
def test_component_text_keeps_aa_contrast_in_both_themes(theme: str) -> None:
    tokens = _theme(theme)
    for pair in COMPONENT_TEXT_PAIRS:
        assert _ratio(tokens, pair) >= 4.5, (theme, pair, _ratio(tokens, pair))


@pytest.mark.parametrize("theme", ["default", "high-contrast"])
def test_field_edges_and_rings_stand_out_in_both_themes(theme: str) -> None:
    tokens = _theme(theme)
    for pair in COMPONENT_EDGE_PAIRS:
        assert _ratio(tokens, pair) >= 3, (theme, pair, _ratio(tokens, pair))
