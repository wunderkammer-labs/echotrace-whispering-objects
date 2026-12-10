import subprocess
from pathlib import Path

import pytest

LAUNCH = Path("deployment/launch")
GENERATION = "0f8c1d2e-3a4b-4c5d-8e6f-7a8b9c0d1e2f"
STUB = '#!/bin/sh\nprintf "%s\\n" "$0" "$@"\n'


def staged_launcher(tmp_path: Path, generation: str = GENERATION) -> Path:
    root = tmp_path / "state"
    runtime = root / "generations" / generation / "runtime" / "bin"
    runtime.mkdir(parents=True)
    for name in ("python", "gunicorn"):
        stub = runtime / name
        stub.write_text(STUB)
        stub.chmod(0o755)
    (root / "current").write_text(generation + "\n")
    script = tmp_path / "launch"
    script.write_text(
        LAUNCH.read_text()
        .replace("/var/lib/echotrace", str(root))
        .replace("/etc/echotrace", str(tmp_path / "etc"))
    )
    script.chmod(0o755)
    return script


def launched(script: Path, service: str) -> list[str]:
    result = subprocess.run(
        [str(script), service], capture_output=True, text=True, check=True, timeout=5
    )
    return result.stdout.splitlines()[1:]


def test_web_service_receives_only_gunicorn_options(tmp_path: Path) -> None:
    assert launched(staged_launcher(tmp_path), "web") == [
        "--bind",
        "unix:/run/echotrace-web/web.sock",
        "--umask",
        "7",
        "--workers",
        "1",
        "--worker-class",
        "gthread",
        "--threads",
        "4",
        "hub.dashboard.gateway:from_environment()",
    ]


FALLBACK = ["--fallback-socket", "/run/echotrace-host/recovery.sock"]


@pytest.mark.parametrize(
    ("service", "arguments"),
    [
        ("core", ["hub.main", "--config", "etc/hub.json"]),
        ("node", ["nodes.main", "--config", "etc/node.json"]),
        (
            "recovery",
            ["hub.recovery_cli", "--socket", "/run/echotrace-core/recovery.sock", *FALLBACK],
        ),
        (
            "host-recovery",
            ["hub.host_recovery", "--socket", "/run/echotrace-host/control.sock", *FALLBACK],
        ),
    ],
)
def test_python_services_start_their_module_in_isolated_mode(
    tmp_path: Path, service: str, arguments: list[str]
) -> None:
    expected = [
        value if value.startswith(("/", "-", "hub.", "nodes.")) else str(tmp_path / value)
        for value in arguments
    ]
    assert launched(staged_launcher(tmp_path), service) == ["-Im", *expected]


@pytest.mark.parametrize("pointer", ["../escape", "not-a-generation", GENERATION.upper()])
def test_an_invalid_generation_pointer_refuses_to_start(tmp_path: Path, pointer: str) -> None:
    script = staged_launcher(tmp_path)
    (tmp_path / "state" / "current").write_text(pointer + "\n")
    result = subprocess.run([str(script), "core"], capture_output=True, timeout=5)
    assert result.returncode == 64


def test_an_unknown_service_refuses_to_start(tmp_path: Path) -> None:
    result = subprocess.run(
        [str(staged_launcher(tmp_path)), "shell"], capture_output=True, timeout=5
    )
    assert result.returncode == 64
