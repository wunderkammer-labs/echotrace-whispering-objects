import json
import sys
from subprocess import run

from sim.memory import BUDGET_EXCEEDED, MIB, run_capped


def test_fast_process_has_peak_and_preserves_exit_status() -> None:
    result = run_capped([sys.executable, "-c", "raise SystemExit(7)"], 1024 * MIB)
    assert result.returncode == 7
    assert 0 < result.peak_bytes <= result.limit_bytes
    assert not result.exceeded


def test_cli_kills_a_process_that_exceeds_its_budget() -> None:
    result = run(
        [
            sys.executable,
            "-m",
            "sim.memory",
            "--limit-mib",
            "48",
            "--",
            sys.executable,
            "-c",
            "import time; data = bytearray(80 * 1024**2); time.sleep(5)",
        ],
        capture_output=True,
        text=True,
        timeout=4,
        check=False,
    )
    report = json.loads(result.stderr)
    assert result.returncode == BUDGET_EXCEEDED
    assert report["exceeded"]
    assert report["peak_bytes"] > report["limit_bytes"]
    assert report["returncode"] < 0
