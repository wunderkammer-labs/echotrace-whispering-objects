import argparse
import json
import os
import signal
import subprocess
import sys
import time
from dataclasses import asdict, dataclass

import psutil

MIB = 1024**2
POLL_SECONDS = 0.02
BUDGET_EXCEEDED = 125


@dataclass(frozen=True)
class MemoryResult:
    limit_bytes: int
    peak_bytes: int
    exceeded: bool
    returncode: int


def group_resident_bytes(process: psutil.Process) -> int:
    try:
        members = [process, *process.children(recursive=True)]
    except psutil.NoSuchProcess:
        return 0
    resident = 0
    for member in members:
        try:
            resident += member.memory_info().rss
        except psutil.NoSuchProcess:
            pass
    return resident


def kill_group(pid: int) -> None:
    try:
        os.killpg(pid, signal.SIGKILL)
    except ProcessLookupError:
        pass


def run_capped(command: list[str], limit_bytes: int) -> MemoryResult:
    if limit_bytes <= 0 or not command:
        raise ValueError("A command and positive memory limit are required")
    if sys.platform not in ("darwin", "linux"):
        raise RuntimeError("The memory runner supports macOS and Linux")
    child = subprocess.Popen(command, start_new_session=True)
    try:
        peak = 0
        process = psutil.Process(child.pid)
        while True:
            waited, status, usage = os.wait4(child.pid, os.WNOHANG)
            if waited:
                break
            peak = max(peak, group_resident_bytes(process))
            if peak > limit_bytes:
                kill_group(child.pid)
                _, status, usage = os.wait4(child.pid, 0)
                break
            time.sleep(POLL_SECONDS)
        child.returncode = os.waitstatus_to_exitcode(status)
        peak = max(peak, usage.ru_maxrss * (1 if sys.platform == "darwin" else 1024))
        return MemoryResult(limit_bytes, peak, peak > limit_bytes, child.returncode)
    finally:
        kill_group(child.pid)
        if child.returncode is None:
            child.wait()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit-mib", type=int, required=True)
    parser.add_argument("command", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    command = args.command[1:] if args.command[:1] == ["--"] else args.command
    if args.limit_mib <= 0 or not command:
        parser.error("Provide a positive memory limit and a command after --")
    result = run_capped(command, args.limit_mib * MIB)
    print(json.dumps(asdict(result)), file=sys.stderr)
    if result.exceeded:
        return BUDGET_EXCEEDED
    return result.returncode if result.returncode >= 0 else 128 - result.returncode


if __name__ == "__main__":
    raise SystemExit(main())
