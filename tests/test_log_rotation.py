"""Tests for CsvEventLogger log rotation."""

from __future__ import annotations

import csv
import os
import time
from datetime import datetime, timezone
from pathlib import Path

from hub.event_logging import CsvEventLogger


def _create_csv(
    logs_dir: Path,
    name: str,
    mtime_offset_days: int = 0,
) -> Path:
    """Create a dummy CSV file with a specific modification time."""
    path = logs_dir / name
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(
            f, fieldnames=["timestamp", "event", "node_id", "detail"]
        )
        writer.writeheader()
        writer.writerow({
            "timestamp": datetime.now(tz=timezone.utc).isoformat(),
            "event": "test",
            "node_id": "node1",
            "detail": "hello",
        })

    # Set modification time to simulate age.
    old_time = time.time() - (mtime_offset_days * 86400)
    os.utime(path, (old_time, old_time))
    return path


def test_rotate_deletes_old_files(tmp_path: Path) -> None:
    """Files older than max_age_days should be deleted."""
    _create_csv(tmp_path, "2020-01-01_events.csv", mtime_offset_days=100)
    _create_csv(tmp_path, "2025-06-01_events.csv", mtime_offset_days=10)

    logger = CsvEventLogger(tmp_path, max_age_days=90)
    logger._rotate_logs()  # noqa: SLF001 - intentional internal call

    remaining = sorted(tmp_path.glob("*_events.csv"))
    assert len(remaining) == 1
    assert "2025-06-01" in str(remaining[0])


def test_rotate_deletes_oldest_when_over_size_limit(tmp_path: Path) -> None:
    """When total size exceeds limit, oldest files are deleted first."""
    # Create several small CSV files.
    for i in range(5):
        _create_csv(tmp_path, f"2024-01-{i + 1:02d}_events.csv", mtime_offset_days=30)

    logger = CsvEventLogger(tmp_path, max_age_days=90, max_total_size_mb=0.0001)
    logger._rotate_logs()  # noqa: SLF001 - intentional internal call

    remaining = sorted(tmp_path.glob("*_events.csv"))
    assert len(remaining) < 5


def test_rotate_does_nothing_when_under_limits(tmp_path: Path) -> None:
    """No files should be deleted when under both age and size limits."""
    _create_csv(tmp_path, "2025-06-01_events.csv", mtime_offset_days=1)

    logger = CsvEventLogger(
        tmp_path, max_age_days=90, max_total_size_mb=500.0
    )
    before_count = len(list(tmp_path.glob("*_events.csv")))
    logger._rotate_logs()  # noqa: SLF001 - intentional internal call
    after_count = len(list(tmp_path.glob("*_events.csv")))

    assert before_count == after_count


def test_log_disk_usage_returns_correct_metrics(tmp_path: Path) -> None:
    """log_disk_usage should report accurate file count and total size."""
    _create_csv(tmp_path, "2025-06-01_events.csv", mtime_offset_days=1)
    _create_csv(tmp_path, "2025-06-02_events.csv", mtime_offset_days=0)

    logger = CsvEventLogger(tmp_path)
    usage = logger.log_disk_usage()
    logger.close()

    assert usage["total_files"] == 2
    assert usage["oldest_file"] == "2025-06-01_events.csv"
    assert usage["newest_file"] == "2025-06-02_events.csv"
    assert isinstance(usage["total_size_mb"], float)


def test_log_disk_usage_empty_directory(tmp_path: Path) -> None:
    """When no CSV files exist, metrics should show zeros."""
    logger = CsvEventLogger(tmp_path)
    usage = logger.log_disk_usage()

    assert usage["total_files"] == 0
    assert usage["total_size_mb"] == 0.0


def test_rotate_preserves_today_file(tmp_path: Path) -> None:
    """The current day's log file should never be deleted during rotation."""
    today = datetime.now(tz=timezone.utc).strftime("%Y-%m-%d")
    _create_csv(tmp_path, f"{today}_events.csv", mtime_offset_days=0)

    logger = CsvEventLogger(
        tmp_path, max_age_days=90, max_total_size_mb=0.0001
    )
    logger._rotate_logs()  # noqa: SLF001 - intentional internal call

    remaining = list(tmp_path.glob("*_events.csv"))
    assert len(remaining) == 1
    assert today in str(remaining[0])


def test_rotate_sets_last_rotation_timestamp(tmp_path: Path) -> None:
    """After rotation, log_disk_usage should include last_rotation ISO string."""
    _create_csv(tmp_path, "2025-06-01_events.csv", mtime_offset_days=30)

    logger = CsvEventLogger(tmp_path)
    logger._rotate_logs()  # noqa: SLF001 - intentional internal call
    usage = logger.log_disk_usage()

    assert usage["last_rotation"] is not None
    assert isinstance(usage["last_rotation"], str)
    # Verify it parses as a valid ISO datetime
    datetime.fromisoformat(usage["last_rotation"])


def test_log_disk_usage_empty_has_null_last_rotation(tmp_path: Path) -> None:
    """When no rotation has occurred, last_rotation should be null."""
    logger = CsvEventLogger(tmp_path)
    usage = logger.log_disk_usage()

    assert usage["last_rotation"] is None
