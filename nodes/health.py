from pathlib import Path

THERMAL = Path("/sys/class/thermal/thermal_zone0/temp")
FAULTS = {"none", "audio", "sensor", "storage"}


def temperature_mc(path: Path = THERMAL) -> int | None:
    try:
        return int(path.read_text(encoding="ascii").strip())
    except (OSError, ValueError):
        return None


def fault(
    *, audio: bool, sensor: bool, storage_free: int, reader: bool = False
) -> str:
    if storage_free < 0:
        return "storage"
    if audio:
        return "audio"
    if sensor:
        return "sensor"
    if reader:
        return "reader"
    return "none"
