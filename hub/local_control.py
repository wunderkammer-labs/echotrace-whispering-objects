import grp
import json
import os
import socket
import struct
from collections.abc import Callable
from pathlib import Path
from typing import Protocol

from shared.mqtt_topics import fields

CONTROL_LIMIT = 4096


class PacketReader(Protocol):
    def readline(self, size: int = -1, /) -> bytes: ...


class PacketWriter(Protocol):
    def write(self, data: bytes, /) -> int: ...

    def flush(self) -> None: ...


def read_packet(stream: PacketReader) -> dict[str, object]:
    line = stream.readline(CONTROL_LIMIT + 1)
    if not line.endswith(b"\n") or len(line) > CONTROL_LIMIT:
        raise ValueError("Invalid local control request")
    return fields(json.loads(line.decode("utf-8")))


def write_packet(stream: PacketWriter, packet: dict[str, object]) -> None:
    data = json.dumps(packet, allow_nan=False, separators=(",", ":")).encode() + b"\n"
    if len(data) > CONTROL_LIMIT:
        raise ValueError("Response is too large")
    stream.write(data)
    stream.flush()


class ControlSocket:
    def __init__(
        self,
        path: Path,
        group: str | None = None,
        peer_uid: int | None = None,
    ) -> None:
        self.path = path
        self.peer_uid = peer_uid
        self.listener = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        try:
            self.listener.bind(str(path))
            path.chmod(0o660)
            if group is not None:
                os.chown(path, -1, grp.getgrnam(group).gr_gid)
            self.listener.listen(4)
            self.listener.setblocking(False)
        except BaseException:
            self.listener.close()
            raise

    def poll(
        self,
        handle: Callable[[dict[str, object]], dict[str, object]],
        challenge: Callable[[], dict[str, object]] | None = None,
    ) -> None:
        try:
            client, _ = self.listener.accept()
        except BlockingIOError:
            return
        with client:
            if self.peer_uid is not None:
                if not hasattr(socket, "SO_PEERCRED"):
                    return
                peer = client.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12)
                if struct.unpack("3i", peer)[1] != self.peer_uid:
                    return
            client.settimeout(0.4)
            try:
                with client.makefile("rwb") as connection:
                    if challenge is not None:
                        write_packet(connection, challenge())
                    try:
                        result = handle(read_packet(connection))
                    except (ValueError, OSError, RuntimeError):
                        result = {"error": "Local operation refused"}
                    write_packet(connection, result)
            except (BrokenPipeError, TimeoutError):
                return

    def close(self) -> None:
        self.listener.close()
        self.path.unlink(missing_ok=True)
