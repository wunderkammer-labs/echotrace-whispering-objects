import argparse
import io
import ipaddress
import json
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory

from shared.recovery_keys import public_key

HOST = "echotrace.local"
HOST_ALIAS = "echotrace-recovery"
PORT = "22223"
MIN_UTC_MS = 946_684_800_000
MAX_UTC_MS = 4_102_444_800_000


def timestamp(value: str) -> int:
    date = datetime.fromisoformat(value[:-1] + "+00:00" if value.endswith("Z") else value)
    if date.tzinfo is None:
        raise ValueError("Include a time zone offset, or use Z for UTC.")
    millis = int(date.timestamp() * 1000)
    if not MIN_UTC_MS <= millis < MAX_UTC_MS:
        raise ValueError("Choose a date from 2000 through 2099.")
    return millis


def request(
    host: str, identity: Path, host_key: Path, action: str, utc_ms: int | None = None,
) -> dict[str, object]:
    if host != HOST:
        host = str(ipaddress.ip_address(host))
    payload: dict[str, object] = {"action": action}
    if utc_ms is not None:
        payload["utc_ms"] = utc_ms
    pin = public_key(host_key)
    with TemporaryDirectory(prefix="echotrace-recovery-") as work:
        known_hosts = Path(work) / "known_hosts"
        known_hosts.write_text(f"{HOST_ALIAS} {pin}\n", encoding="ascii")
        options = (
            "StrictHostKeyChecking=yes", "GlobalKnownHostsFile=none", "UpdateHostKeys=no",
            "CheckHostIP=no", "HostKeyAlgorithms=ssh-ed25519", f"HostKeyAlias={HOST_ALIAS}",
            f'UserKnownHostsFile="{known_hosts}"', "IdentitiesOnly=yes", "ClearAllForwardings=yes",
            "PreferredAuthentications=publickey", "ConnectTimeout=5", "BatchMode=yes",
        )
        command = ["ssh", "-F", "none", "-T", "-p", PORT, "-i", str(identity.resolve())]
        for option in options:
            command.extend(("-o", option))
        command.extend(("-l", HOST_ALIAS, "--", host))
        finished = subprocess.run(
            command, input=json.dumps(payload).encode() + b"\n", stdout=subprocess.PIPE,
            timeout=15, check=False,
        )
    if finished.returncode:
        raise ValueError("The hub could not be verified or the recovery key was refused.")
    data = io.BytesIO(finished.stdout).readline(4097)
    if not data.endswith(b"\n") or len(data) > 4096 or data != finished.stdout:
        raise ValueError("The hub returned an invalid reply.")
    reply = json.loads(data)
    if not isinstance(reply, dict):
        raise ValueError("The hub returned an invalid reply.")
    if "error" in reply:
        raise ValueError("The hub refused the recovery request.")
    return dict(reply)


def main() -> None:
    parser = argparse.ArgumentParser(description="Check or repair the hub clock and HTTPS.")
    parser.add_argument("--key", type=Path, required=True, help="your recovery identity file")
    parser.add_argument("--hub-key", type=Path, required=True, help="verified hub public host key")
    parser.add_argument("--host", default=HOST, help="hub name or numeric address")
    methods = parser.add_subparsers(dest="action", required=True)
    methods.add_parser("status", help="check the clock")
    clock = methods.add_parser("set-time", help="set the clock")
    clock.add_argument("time", help="local time with offset, for example 2026-12-17T14:30:00-05:00")
    methods.add_parser("repair-certificates", help="renew the hub’s HTTPS and broker certificates")
    args = parser.parse_args()
    try:
        value = timestamp(args.time) if args.action == "set-time" else None
        action = {
            "status": "status", "set-time": "set_time", "repair-certificates": "renew_certificates",
        }[args.action]
        outcome = request(args.host, args.key, args.hub_key, action, value)
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        parser.exit(1, f"{error}\n")
    if outcome.get("verified") is True:
        print("Hub HTTPS verified.")
    elif outcome.get("queued") is True:
        print("The hub accepted the change and will verify it when it starts.")
    elif action == "set_time":
        print("Clock set. Repair the hub certificates before opening the exhibit.")
    elif action == "status" and type(clock_ms := outcome.get("clock_ms")) is int:
        wall = datetime.fromtimestamp(clock_ms / 1000, tz=timezone.utc)
        print(f"Hub clock reads {wall:%Y-%m-%d %H:%M:%S} UTC.")
        if outcome.get("pause") is True:
            print("The hub is paused for clock or certificate recovery.")
    else:
        parser.exit(1, "The hub returned an invalid reply.\n")


if __name__ == "__main__":
    main()
