from pathlib import Path

import pytest
import tomllib  # type: ignore[import-not-found]

from hub import __version__
from scripts.verify_isolation import allowed, inspect_imports


@pytest.mark.parametrize(
    "path",
    ["docker-compose.yml", "archive/hub.py", "hub/dashboard_app.py", "tests/test_old.py"],
)
def test_historical_roots_and_commands_are_outside_the_allowlist(path: str) -> None:
    assert not allowed(Path(path))


@pytest.mark.parametrize(
    ("path", "expected"),
    [
        ("docs/images/readme/dashboard-normal-day.png", True),
        ("docs/images/readme/notes.txt", False),
        ("docs/images/other/dashboard.png", False),
    ],
)
def test_only_readme_screenshots_are_allowed_as_document_images(path: str, expected: bool) -> None:
    assert allowed(Path(path)) is expected


@pytest.mark.parametrize(
    "source",
    ["import content_pack", "import importlib as loader", "__import__('historical')"],
)
def test_runtime_rejects_undeclared_or_dynamic_imports(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    source: str,
) -> None:
    monkeypatch.chdir(tmp_path)
    path = Path("hub/module.py")
    path.parent.mkdir()
    path.write_text(source)
    with pytest.raises(ValueError, match="undeclared or dynamic import|dynamic code loading"):
        inspect_imports(path)


def test_the_package_version_matches_pyproject() -> None:
    pyproject = tomllib.loads(Path("pyproject.toml").read_text())
    assert pyproject["project"]["version"].split(".dev")[0] == __version__
