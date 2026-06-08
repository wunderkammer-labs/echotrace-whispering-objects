# System Health Telemetry — Implementation Plan

## Problem

Nodes only report heartbeat timestamps with no system health data. There's no monitoring of CPU temperature (RPis throttle at 80°C), disk space on SD cards, memory leaks in long-running processes, or MQTT message queue depth. A node could be "alive" but completely unresponsive.

## Scope

Add system health telemetry collection on nodes, transmission to hub via heartbeat payload, and dashboard display with thresholds/alerts.

---

## Deliverables

### 1. New Module: `pi_nodes/system_health.py`

Five functions that read from `/proc`, `/sys`, and standard library only — no external dependencies:

| Function | Source | Returns | Fallback on non-Pi |
|----------|--------|---------|-------------------|
| `get_cpu_temperature()` | `/sys/class/thermal/thermal_zone0/temp` (raw value in millidegrees) | Celsius float, or `None` if file missing | `None` — heartbeat JSON includes `"cpu_temperature_c": null` so structure stays consistent |
| `get_disk_usage(path="/")` | `shutil.disk_usage()` standard library | `{total_gb, used_gb, free_gb, percent_used}` as floats rounded to 1 decimal | Won't happen — works on any Linux system |
| `get_memory_info()` | `/proc/meminfo` (parse `MemTotal` and `MemAvailable` lines) | `{total_mb, available_mb, used_percent}` | `None` for all values if file unreadable |
| `get_process_uptime()` | `/proc/self/stat` field 22 + `/proc/uptime` | Seconds since process started as float | `None` if either file is missing or unreadable |
| `collect()` | Calls all four above | Aggregated dict matching the spec exactly | Always returns a valid dict — individual fields may be `null` |

No external dependencies. All reads from `/proc`, standard library, and one thermal sysfs path that exists on every Raspberry Pi.

---

### 2. Update: `pi_nodes/node_service.py` — Heartbeat Payload

In `_publish_heartbeat_if_due()` (around line 699), import the new module at the top of the file and add one key to the existing payload dict:

```python
"health": system_health.collect(),
```

This adds ~50 bytes per heartbeat. At 15-second intervals, that's roughly 3 bytes/second average — completely negligible on a local network.

---

### 3. Update: `hub/hub_listener.py` — Telemetry Storage and Threshold Evaluation

Three changes:

**a) Module-level threshold constants** (after the existing `_ACK_PREFIX` line):
```python
CPU_TEMP_WARNING_C = 70.0
CPU_TEMP_CRITICAL_C = 80.0
DISK_USAGE_WARNING_PCT = 85.0
MEMORY_USAGE_WARNING_PCT = 90.0
```

**b) In `_handle_health()`** (around line 450): extract the `"health"` key from incoming heartbeat data and store it in `extra`:
```python
"health": data.get("health", {}),
```

**c) In `HubRuntimeState.snapshot()`** (around line 70): after spreading telemetry fields, evaluate thresholds against health data and append a `"warnings"` list per node. Warning codes:
- `"cpu_temperature_warning"` — temp ≥ 70°C but < 80°C
- `"cpu_temperature_critical"` — temp ≥ 80°C
- `"disk_space_low"` — disk percent_used ≥ 85%
- `"memory_usage_high"` — memory used_percent ≥ 90%

---

### 4. Update: `hub/dashboard_app.py` — Health Problems and API Summary

**a) In `system_problems()`** (around line 641): iterate over discovered nodes' health snapshots and add yellow/red problem cards for any warnings detected. For example:
```python
for warning in health_row.get("warnings", []):
    if "cpu_temperature" in warning:
        problems.append({
            "severity": "red" if "critical" in warning else "yellow",
            "title": f"{display_name} CPU temperature is {temp}°C.",
            "action": "Check ventilation and airflow around the Raspberry Pi. High temperatures can cause throttling or hardware damage.",
            "node_id": node_id,
        })
```

**b) In `/api/health` endpoint** (around line 1193): add a `"health_summary"` key with aggregated stats:
- `max_cpu_temperature_c`: highest CPU temp across all nodes
- `nodes_with_disk_warnings`: count of nodes at ≥85% disk usage
- `nodes_with_memory_warnings`: count of nodes at ≥90% memory usage
- `critical_nodes`: list of node IDs exceeding critical thresholds

---

### 5. Update: `hub/templates/nodes.html` — System Health Expandable Section

Insert a new `<details>` block inside each node card, placed after the existing "Technical details" panel and before "Technician tools". It shows:

- **CPU temperature**: color-coded inline (green < 70°C, yellow 70–80°C, red ≥ 80°C) with tooltip on warning/critical
- **Disk usage**: thin progress bar with percentage label
- **Memory usage**: thin progress bar with percentage label  
- **Uptime**: human-readable format like "3 days, 2 hours" (formatted in template using existing `_format_age_seconds()` pattern — pass raw seconds, let Jinja handle formatting)

Nodes that have any warnings get a small warning icon (`⚠`) next to the card header. Hovering shows a tooltip: *"CPU temperature is 76°C. Ensure ventilation is unobstructed."*

The health data flows through the existing `health` dict passed from the route — no new template variables needed since `system_problems()` already evaluates warnings and passes them via the context. The `/nodes` route gets `health = ctx.health_snapshot()`, which calls `controller.get_health_snapshot()`, which calls `runtime.snapshot()` — so the `"warnings"` list will be available in `health_row`.

---

### 6. Update: `hub/static/css/style.css` — Health Bar Styles

Two new utility classes following the existing design system:
- `.health-bar` — a thin rounded background track (10px tall, light gray border)
- `.health-bar-fill` — an inner div with dynamic width percentage and color class (`success`, `warning`, or `danger`)

Colors use the existing CSS variables (`--success`, `--warning`, `--danger`). This matches the pattern used elsewhere in the codebase (status-dot, step-badge, etc.).

---

### 7. Tests: `tests/test_system_health.py` — 9 Tests

Following patterns from `test_node_smoke.py` and `test_hub_listener_sync.py`:

| Test | What it verifies | How it mocks |
|------|-----------------|--------------|
| `test_get_cpu_temperature_returns_celsius` | Reads temp file, divides by 1000 | monkeypatch `open()` to return `"65432"` → expects `65.432` |
| `test_get_cpu_temperature_returns_none_on_missing_file` | Returns `None` when thermal zone doesn't exist | monkeypatch `Path.exists()` or `open()` to raise `FileNotFoundError` |
| `test_get_disk_usage_returns_correct_structure` | Maps `shutil.disk_usage` result to GB dict with percent_used | monkeypatch `shutil.disk_usage` to return named tuple |
| `test_get_memory_info_parses_meminfo` | Computes used_percent from MemTotal/MemAvailable | monkeypatch `open()` to return fake `/proc/meminfo` content |
| `test_get_process_uptime_returns_seconds` | Parses starttime and uptime files | monkeypatch both `/proc/self/stat` and `/proc/uptime` |
| `test_collect_aggregates_all_metrics` | Returns dict with all expected keys | mock each individual function, verify structure |
| `test_collect_handles_none_values_gracefully` | When temp is None (non-Pi), collect still returns valid dict | mock `get_cpu_temperature` to return `None`, verify `"cpu_temperature_c": null` in result |
| `test_snapshot_includes_health_warnings_for_high_temp` | HubRuntimeState.snapshot() adds warning codes | inject health data with high temp, assert warnings list contains expected codes |
| `test_snapshot_no_warnings_when_all_healthy` | No false positives when metrics are normal | inject healthy values, assert `"warnings": []` or absent |

---

### 8. Documentation Updates (3 files)

**a) `README.md` — Update Object Status description (line ~82):**

Add a sentence to the existing Object Status description:
> *Object Status* — Lists every exhibit object with its staff-facing name, current health status, and quick-action buttons for sound, light, and sensor tests. Each entry now includes a System Health panel showing CPU temperature, disk usage, memory usage, and uptime at a glance. Color-coded indicators (green, yellow, red) help you spot overheating or storage issues before they cause problems. Select an object to open the Node Configuration form where you can edit GPIO pins, proximity thresholds, audio volume, and accessibility settings with real-time validation.

**b) `docs/admin_playbook.md` — Three additions:**

1. **New troubleshooting entry** in the existing table (after "An object needs different distance thresholds..."):
> | A node shows a yellow or red temperature warning | The Raspberry Pi is running hotter than normal. Yellow means 70–80°C (check ventilation). Red means above 80°C (act quickly — prolonged heat can damage hardware). Open **Object Status**, expand the System Health section for that object, and check airflow around the Pi. Remove any obstructions, ensure vents are clear, and consider adding a small fan if this happens regularly. |

2. **Update Maintenance Schedule** (line 78):
> - **Monthly**: Update content packs as needed, review system packages, check disk space and CPU temperature in Object Status > System Health, and verify memory usage is stable across all nodes.

3. **New section after "During Public Hours"** — a brief note about health monitoring:
> ### Monitoring Node Health During Gallery Hours
> 
> The Object Status page now shows live system health for each object. You do not need to take action on every yellow indicator, but you should check it during your daily walk-through:
> - **Green** means the node is operating normally — no action needed.
> - **Yellow** (CPU temperature 70–80°C, disk usage above 85%, or memory above 90%) means you should investigate during your next gallery walkthrough. Check that vents are unobstructed and consider rebooting the node if the reading seems unusual.
> - **Red** (CPU temperature above 80°C) means immediate attention is needed. Open Fix an Issue for guidance, or check ventilation and airflow around that object right away. Prolonged operation at this temperature can cause the Raspberry Pi to slow down or shut off to protect itself.

**c) `docs/evaluation_metrics.md` — One addition:**

In the "Logged Events" section, add a note about what heartbeat data now includes:
> - `heartbeat_received`: Node health beacons for uptime and disconnect detection. Each heartbeat now also carries system telemetry including CPU temperature, disk usage, memory usage, and process uptime. This data helps staff identify hardware issues (overheating, full SD cards) before they cause outages.

---

### Commissioning Page (`hub/templates/commission.html`) — Skipped

Skipping health alerts on the commissioning page for now. The Object Status page (`/nodes`) is where staff will see per-node health details, and the Fix an Issue page (`/problems`) will surface critical warnings via `system_problems()`. Adding it to commission would require passing extra data through the route context, which adds complexity without much benefit since commission.html is a high-level overview.

---

### Screenshot Updates — Deferred

The Object Status page will look different with the new System Health section. Screenshots (`nodes.png`) will be captured after implementation and reviewed separately.

---

## Summary of All Changes

| File | Action | Lines Changed (est.) |
|------|--------|---------------------|
| `pi_nodes/system_health.py` | **Create** — new module | ~120 lines |
| `pi_nodes/node_service.py` | Modify heartbeat payload + import | +3 lines |
| `hub/hub_listener.py` | Add constants, store health, evaluate warnings in snapshot | ~40 lines |
| `hub/dashboard_app.py` | Add health problems to system_problems(), add health_summary to /api/health | ~50 lines |
| `hub/templates/nodes.html` | Add System Health details section per node card | ~30 lines |
| `hub/static/css/style.css` | Add .health-bar and .health-bar-fill styles | ~20 lines |
| `tests/test_system_health.py` | **Create** — 9 tests | ~150 lines |
| `README.md` | Update Object Status description | +1 sentence |
| `docs/admin_playbook.md` | Add troubleshooting entry, update maintenance schedule, add health monitoring section | ~25 lines |
| `docs/evaluation_metrics.md` | Note heartbeat telemetry expansion | +1 sentence |

**Total: 1 new file, 4 modified files, 3 documentation updates.**

## Design Decisions

1. **No external dependencies** — All reads from `/proc`, `/sys`, and standard library (`shutil`). This keeps the node service lightweight and avoids adding `psutil` or similar packages to the requirements.

2. **Graceful degradation on non-Pi systems** — Each function returns `None` for its metric when the source file doesn't exist (e.g., thermal zone on a workstation). The `collect()` dict always has all keys present, so heartbeat JSON structure stays consistent regardless of hardware.

3. **Uptime formatting follows existing pattern** — Raw seconds are passed to the template; Jinja handles human-readable formatting using `_format_age_seconds()`, matching how `age` is already displayed for heartbeat staleness.

4. **Thresholds as module-level constants** — Placed in `hub_listener.py` alongside other configuration values, making them easy to find and adjust without searching through logic.

5. **Warning codes are machine-readable strings** — `"cpu_temperature_warning"`, `"disk_space_low"` etc. allow the dashboard to style warnings consistently (yellow vs red) while keeping the template logic simple.
