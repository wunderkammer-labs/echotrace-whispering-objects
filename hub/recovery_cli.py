import argparse
import socket
import sys
from pathlib import Path

from hub.local_control import read_packet, write_packet

UNREACHABLE = (FileNotFoundError, ConnectionRefusedError)


def relay(path: Path, request: dict[str, object]) -> dict[str, object]:
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as client:
        client.settimeout(5)
        client.connect(str(path))
        with client.makefile("rwb") as connection:
            challenge = read_packet(connection)
            write_packet(connection, {**request, "nonce": challenge["nonce"]})
            return read_packet(connection)


def relay_with_fallback(
    core: Path, fallback: Path, request: dict[str, object]
) -> dict[str, object]:
    try:
        return relay(core, request)
    except UNREACHABLE:
        if request.get("action") == "status":
            raise
        return relay(fallback, request)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--socket", type=Path, required=True)
    parser.add_argument("--fallback-socket", type=Path, required=True)
    args = parser.parse_args()
    try:
        result = relay_with_fallback(
            args.socket, args.fallback_socket, read_packet(sys.stdin.buffer)
        )
    except (ValueError, OSError, KeyError):
        result = {"error": "Recovery is unavailable"}
    write_packet(sys.stdout.buffer, result)


if __name__ == "__main__":
    main()
