import ast
import os
import shutil
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

PACKAGES = frozenset({"hub", "nodes", "shared"})
RUNTIME = PACKAGES | {"sim"}
RUNTIME_IMPORTS = {
    "bleak",
    "flask",
    "gpiozero",
    "gunicorn",
    "jinja2",
    "paho",
    "sounddevice",
    "vl53l1x",
    "weasyprint",
    "werkzeug",
}
DYNAMIC_MODULES = {"ctypes", "importlib", "runpy", "zipimport"}
ROOT_FILES = {
    ".flake8",
    ".gitignore",
    ".gitlab-ci.yml",
    ".python-version",
    "CONTRIBUTING.md",
    "LICENSE",
    "Makefile",
    "PRODUCT.md",
    "README.md",
    "SCREENSHOTS.md",
    "echotrace_logo.svg",
    "eslint.config.mjs",
    "package-lock.json",
    "package.json",
    "pyproject.toml",
    "playwright.config.mjs",
    "uv.lock",
}
COMMAND_FILES = {
    ".githooks/pre-commit",
    "scripts/tokens.mjs",
    "scripts/staff_demo_server.py",
    "scripts/verify_isolation.py",
    "scripts/visual-components.mjs",
    "scripts/visual-diff.mjs",
    "scripts/visual-lib.mjs",
    "scripts/visual-seed.mjs",
    "deployment/launch",
    "deployment/echotrace-core.service",
    "deployment/echotrace-node.service",
    "deployment/echotrace-web.service",
    "deployment/echotrace-broker.service",
    "deployment/sshd-recovery.conf",
    "deployment/echotrace-host-recovery.service",
    "deployment/echotrace-ssh-recovery.service",
}
FONT_LICENSE = Path("hub/dashboard/static/fonts/OFL.txt")
DASHBOARD_ASSET_SUFFIXES = {".css", ".js", ".svg", ".woff2"}
OLD_ENTRIES = ("dashboard_app.py", "hub_listener.py", "docker-compose", "content_pack")


def project_paths() -> list[Path]:
    inventory = os.environ.get("ECHOTRACE_INVENTORY")
    if inventory:
        raw = Path(inventory).read_bytes()
    else:
        raw = subprocess.check_output(
            ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
        )
    return sorted(Path(os.fsdecode(path)) for path in set(raw.split(b"\0")) if path)


def allowed(path: Path) -> bool:
    path_name = path.as_posix()
    if path.is_absolute() or ".." in path.parts or path.name in OLD_ENTRIES:
        return False
    if path_name in ROOT_FILES | COMMAND_FILES:
        return True
    if path == FONT_LICENSE:
        return True
    if path.is_relative_to("hub/dashboard/static"):
        return path.suffix in DASHBOARD_ASSET_SUFFIXES
    if path.is_relative_to("hub/dashboard/templates/staff/icons"):
        return path.suffix == ".svg"
    if path.is_relative_to("hub/dashboard/templates"):
        return path.suffix == ".html"
    if path.is_relative_to("tests/visual/differences"):
        return path.suffix == ".md"
    if path.is_relative_to("scripts/component_demos"):
        return path.suffix in {".html", ".css", ".js"}
    if path_name == "tests/visual/components.json":
        return True
    if path.is_relative_to("sim/traces"):
        return path.suffix == ".trace"
    if path.parts[0] in RUNTIME:
        return path.suffix == ".py"
    if path.is_relative_to("docs/images/readme"):
        return path.suffix == ".png"
    if path.parts[0] == "docs":
        return path.suffix in {".md", ".json"}
    if path.is_relative_to("assets/branding"):
        return path.suffix in {".svg", ".md"}
    if path.is_relative_to("tests/visual/reference"):
        return path.suffix == ".png" or path_name == "tests/visual/reference/manifest.json"
    if path.is_relative_to("tests/unit") or path.is_relative_to("tests/integration"):
        return path.suffix == ".py"
    return path.is_relative_to("tests/e2e") and path.suffix == ".mjs"


def inspect_imports(path: Path) -> None:
    root = path.parts[0]
    imports = PACKAGES | RUNTIME_IMPORTS | sys.stdlib_module_names
    if root == "sim":
        imports |= {"psutil", "sim"}
    imports -= DYNAMIC_MODULES
    for node in ast.walk(ast.parse(path.read_bytes(), filename=str(path))):
        modules = []
        if isinstance(node, ast.Import):
            modules = [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom) and not node.level and node.module:
            modules = [node.module]
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            for name in modules:
                if name.split(".")[0] not in imports:
                    raise ValueError(f"{path}:{node.lineno}: undeclared or dynamic import {name}")
        if isinstance(node, ast.Name) and node.id in {"__import__", "eval", "exec"}:
            raise ValueError(f"{path}:{node.lineno}: dynamic code loading")
        if isinstance(node, ast.Attribute) and (
            node.attr == "path" and isinstance(node.value, ast.Name) and node.value.id == "sys"
        ):
            raise ValueError(f"{path}:{node.lineno}: runtime import path access")


def inspect_paths(paths: list[Path]) -> list[Path]:
    packaged = []
    for path in paths:
        if not allowed(path) or path.is_symlink() or not path.is_file():
            raise ValueError(f"Unexpected project path {path}")
        if path.parts[0] in RUNTIME and path.suffix == ".py":
            inspect_imports(path)
        if path.parts[0] in PACKAGES:
            packaged.append(path)
    launchers = [path for path in paths if path.is_relative_to("deployment")]
    commands = list(
        map(Path, ("Makefile", ".gitlab-ci.yml", ".githooks/pre-commit", "package.json"))
    )
    for entry in commands + launchers:
        body = entry.read_text()
        if any(old in body for old in OLD_ENTRIES):
            raise ValueError(f"Historical command or service in {entry}")
    return packaged


def verify_package(files: list[Path]) -> None:
    uv = shutil.which("uv")
    if uv is None:
        raise ValueError("Install the pinned uv version in CONTRIBUTING.md")
    with TemporaryDirectory(prefix="echotrace-package-") as directory:
        work = Path(directory)
        source = work / "source"
        source.mkdir()
        for path in [*files, Path("pyproject.toml"), Path("LICENSE")]:
            destination = source / path
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(path, destination)
        env = {"PATH": os.environ["PATH"], "HOME": str(work), "LANG": "C.UTF-8"}

        def run(*args: str) -> None:
            subprocess.run(args, cwd=work, env=env, check=True)

        run(
            uv,
            "build",
            "--quiet",
            "--offline",
            "--no-build-isolation",
            "--wheel",
            "--python",
            sys.executable,
            "--out-dir",
            "dist",
            str(source),
        )
        (wheel,) = (work / "dist").glob("*.whl")
        with ZipFile(wheel) as archive:
            names = archive.namelist()
        content = {name for name in names if ".dist-info/" not in name}
        if len(set(names)) != len(names) or content != {str(path) for path in files}:
            raise ValueError(f"Unexpected wheel contents: {sorted(content)}")

        run(uv, "venv", "--quiet", "--python", sys.executable, "installed")
        python = "installed/bin/python"
        run(
            uv,
            "pip",
            "install",
            "--quiet",
            "--offline",
            "--no-deps",
            "--python",
            python,
            str(wheel),
        )
        run(
            str(work / python),
            "-I",
            "-c",
            "import hub, nodes, shared, sys, importlib.metadata, pathlib\n"
            "dist = importlib.metadata.distribution('echotrace')\n"
            "assert dist.locate_file('hub/__init__.py') == pathlib.Path(hub.__file__)\n"
            "for module in (hub, nodes, shared):\n"
            "    assert pathlib.Path(module.__file__).is_relative_to(sys.prefix)\n",
        )
    output = Path("build/phase-00/package-files.txt")
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text("\n".join(sorted(names)) + "\n")
    print(f"Verified {len(content)} v2 payload files and wheel imports in a fresh environment")


if __name__ == "__main__":
    try:
        verify_package(inspect_paths(project_paths()))
    except ValueError as exc:
        raise SystemExit(str(exc)) from exc
