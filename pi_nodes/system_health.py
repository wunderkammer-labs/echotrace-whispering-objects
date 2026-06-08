"""System health telemetry collection for Raspberry Pi nodes.

Reads CPU temperature, disk usage, memory info, and process uptime from
standard Linux interfaces (/proc, /sys) without external dependencies.
Returns None gracefully on non-Pi systems so heartbeats stay consistent.
"""

from __future__ import annotations

import os
import shutil
from pathlib import Path
from typing import Any


def get_cpu_temperature() -> float | None:
    """Return CPU temperature in Celsius from the first thermal zone.

    Reads /sys/class/thermal/thermal_zone0/temp which reports millidegrees.
    Returns None if the file does not exist (non-Pi hardware).
    """
    thermal_path = Path("/sys/class/thermal/thermal_zone0/temp")
    try:
        raw = thermal_path.read_text(encoding="utf-8").strip()
        return float(raw) / 1000.0
    except (FileNotFoundError, ValueError, OSError):
        return None


def get_disk_usage(path: str = "/") -> dict[str, Any]:
    """Return disk usage statistics for the given mount point.

    Uses shutil.disk_usage() and converts bytes to gigabytes rounded to
    one decimal place. Returns percent_used as an integer percentage.
    """
    usage = shutil.disk_usage(path)
    total_gb = round(usage.total / (1024 ** 3), 1)
    used_gb = round(usage.used / (1024 ** 3), 1)
    free_gb = round(usage.free / (1024 ** 3), 1)
    percent_used = round((usage.used / usage.total) * 100) if usage.total > 0 else 0
    return {
        "total_gb": total_gb,
        "used_gb": used_gb,
        "free_gb": free_gb,
        "percent_used": percent_used,
    }


def get_memory_info() -> dict[str, Any]:
    """Return memory statistics parsed from /proc/meminfo.

    Reads MemTotal and MemAvailable (in kB), converts to megabytes,
    and computes used_percent as (1 - available/total) * 100.
    Returns None values if the file cannot be read.
    """
    meminfo_path = Path("/proc/meminfo")
    try:
        lines = meminfo_path.read_text(encoding="utf-8").splitlines()
        values: dict[str, int] = {}
        for line in lines:
            parts = line.split()
            if len(parts) >= 2 and ":" in parts[0]:
                key = parts[0].rstrip(":")
                values[key] = int(parts[1])
    except (FileNotFoundError, ValueError, OSError):
        return {
            "total_mb": None,
            "available_mb": None,
            "used_percent": None,
        }

    total_kb = values.get("MemTotal", 0)
    available_kb = values.get("MemAvailable", 0)
    total_mb = round(total_kb / 1024, 1) if total_kb > 0 else None
    available_mb = round(available_kb / 1024, 1) if available_kb > 0 else None

    if total_mb and available_mb is not None:
        used_percent = round((1 - (available_mb / total_mb)) * 100, 1)
    else:
        used_percent = None

    return {
        "total_mb": total_mb,
        "available_mb": available_mb,
        "used_percent": used_percent,
    }


def get_process_uptime() -> float | None:
    """Return process uptime in seconds by reading /proc/self/stat.

    Parses field 22 (starttime) from /proc/self/stat and divides the
    system clock tick rate (from /proc/uptime) to compute elapsed time.
    Returns None if either file is unreadable.
    """
    try:
        stat_content = Path("/proc/self/stat").read_text(encoding="utf-8")
        # Field 22 is starttime (index 21 after splitting), but fields 2-3
        # are comm which may contain spaces in parentheses, so we need to
        # find the closing paren first.
        close_paren = stat_content.rfind(")")
        if close_paren < 0:
            return None
        fields_after_comm = stat_content[close_paren + 2:].split()
        starttime = int(fields_after_comm[19])  # field 22 is at index 19 after comm

        uptime_raw = Path("/proc/uptime").read_text(encoding="utf-8").strip()
        uptime_seconds = float(uptime_raw.split()[0])

        clk_tck = os.sysconf(os.sysconf_names["SC_CLK_TCK"])
        process_uptime = uptime_seconds - (starttime / clk_tck)
        return round(max(process_uptime, 0), 1)
    except (FileNotFoundError, ValueError, OSError, IndexError):
        return None


def collect() -> dict[str, Any]:
    """Aggregate all system health metrics into a single dictionary.

    Returns a dict with the following keys:
        cpu_temperature_c: float or None
        disk: {total_gb, used_gb, free_gb, percent_used}
        memory: {total_mb, available_mb, used_percent}
        uptime_seconds: float or None
    """
    return {
        "cpu_temperature_c": get_cpu_temperature(),
        "disk": get_disk_usage("/"),
        "memory": get_memory_info(),
        "uptime_seconds": get_process_uptime(),
    }
