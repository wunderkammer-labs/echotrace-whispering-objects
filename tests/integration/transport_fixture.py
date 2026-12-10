import contextlib
import shutil
import socket
import subprocess
import time
from collections.abc import Iterator
from pathlib import Path

import pytest


def port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def require(name: str) -> str:
    path = shutil.which(name)
    if not path:
        pytest.fail(f"Install {name} for the real transport checks")
    return path


@contextlib.contextmanager
def running(
    command: list[str], log: Path, *, env: dict[str, str] | None = None
) -> Iterator[subprocess.Popen[bytes]]:
    with log.open("wb") as output:
        child = subprocess.Popen(command, stdout=output, stderr=output, env=env)
        try:
            yield child
            assert child.poll() is None, log.read_text()
        finally:
            child.terminate()
            try:
                child.wait(timeout=3)
            except subprocess.TimeoutExpired:
                child.kill()
                child.wait(timeout=3)


def wait_port(target: int) -> None:
    deadline = time.monotonic() + 3
    while time.monotonic() < deadline:
        try:
            with socket.create_connection(("127.0.0.1", target), timeout=0.1):
                return
        except OSError:
            time.sleep(0.025)
    raise AssertionError(f"Listener did not start: {target}")


def wait_socket(path: Path) -> None:
    deadline = time.monotonic() + 3
    while time.monotonic() < deadline and not path.exists():
        time.sleep(0.025)
    assert path.exists()


def local_host(monkeypatch: pytest.MonkeyPatch) -> None:
    resolve = socket.getaddrinfo

    def lookup(
        host: str | None,
        port: int | str | None,
        family: int = 0,
        type: int = 0,
        proto: int = 0,
        flags: int = 0,
    ) -> object:
        return resolve(
            "127.0.0.1" if host == "echotrace.local" else host,
            port,
            family,
            type,
            proto,
            flags,
        )

    monkeypatch.setattr(socket, "getaddrinfo", lookup)
