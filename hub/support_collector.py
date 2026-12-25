import json
import logging
import shutil
import socket
import subprocess
from collections.abc import Callable
from pathlib import Path
from tempfile import TemporaryFile
from typing import IO, cast
from zipfile import ZIP_DEFLATED, ZipFile

from shared import device_snapshot, journal
from shared.mqtt_topics import fields, integer

LOG = logging.getLogger(__name__)
LISTENER = 3
IDLE_SECONDS = 30
READ_SECONDS = 300
REQUEST_BYTES = 200
CONFIGURATION = (
    "/etc/echotrace/hub.json", "/etc/echotrace/nginx.conf", "/etc/echotrace/mosquitto.conf",
    "/etc/echotrace/sshd-recovery.conf", "/etc/echotrace/host-version",
    "/var/lib/echotrace/transport/broker.acl",
)
UNIT_FOLDERS = ("/etc/systemd/system", "/etc/systemd/journald.conf.d")
LOG_FILES = ("/run/echotrace-nginx/nginx-error.log",)


def _journal(archive: ZipFile, name: str, options: tuple[str, ...]) -> None:
    with subprocess.Popen(
        journal.command(*options), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    ) as reader:
        assert reader.stdout is not None and reader.stderr is not None
        with archive.open(name, "w", force_zip64=True) as member:
            shutil.copyfileobj(reader.stdout, member)
        problem = reader.stderr.read().decode("utf-8", "replace").strip()
        if reader.wait(timeout=READ_SECONDS):
            raise journal.JournalUnavailable(problem or "The system journal could not be read.")


def configuration_files() -> list[Path]:
    files = [Path(name) for name in CONFIGURATION]
    for folder in UNIT_FOLDERS:
        files.extend(
            path for path in sorted(Path(folder).rglob("*echotrace*"))
            if path.is_file() and not path.is_symlink()
        )
    return files


def write(destination: IO[bytes], since_ms: int) -> None:
    missing: dict[str, str] = {}

    def attempt(name: str, action: Callable[[], object]) -> None:
        try:
            action()
        except (OSError, ValueError, subprocess.SubprocessError) as error:
            missing[name] = str(error)

    since = f"--since=@{since_ms // 1000}"
    with ZipFile(destination, "w", compression=ZIP_DEFLATED) as archive:
        attempt("journal.jsonl", lambda: _journal(
            archive, "journal.jsonl", ("--output=json", since),
        ))
        for section in device_snapshot.collect():
            archive.writestr(f"snapshot/{section.name}.txt", section.content)
        for path in configuration_files():
            attempt(str(path), lambda path=path: archive.writestr(  # type: ignore[misc]
                f"configuration{path}", path.read_bytes(),
            ))
        for name in LOG_FILES:
            attempt(name, lambda name=name: archive.write(  # type: ignore[misc]
                name, f"logs/{Path(name).name}",
            ))
        archive.writestr("missing.json", json.dumps(missing))


def answer(client: socket.socket) -> None:
    client.settimeout(READ_SECONDS)
    with client.makefile("rwb") as stream, TemporaryFile() as work:
        line = stream.readline(REQUEST_BYTES)
        since_ms = integer(fields(json.loads(line)).get("since_ms"))
        write(cast(IO[bytes], work), since_ms)
        work.seek(0)
        shutil.copyfileobj(work, stream)


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    with socket.socket(fileno=LISTENER) as listener:
        listener.settimeout(IDLE_SECONDS)
        while True:
            try:
                client, _ = listener.accept()
            except TimeoutError:
                return
            with client:
                try:
                    answer(client)
                except (OSError, ValueError):
                    LOG.exception("The hub’s system logs could not be sent.")


if __name__ == "__main__":
    main()
