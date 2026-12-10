from dataclasses import dataclass

APPLE_COMPANY = 0x004C
ALTBEACON_COMPANY = 0x0118
EDDYSTONE_SERVICE = "0000feaa-0000-1000-8000-00805f9b34fb"


def _uuid(data: bytes) -> str:
    raw = data.hex()
    return f"{raw[0:8]}-{raw[8:12]}-{raw[12:16]}-{raw[16:20]}-{raw[20:32]}"


def parse_ibeacon(data: bytes) -> str | None:
    if len(data) != 23 or data[0:2] != b"\x02\x15":
        return None
    major = int.from_bytes(data[18:20], "big")
    minor = int.from_bytes(data[20:22], "big")
    return f"{_uuid(data[2:18])}:{major}:{minor}"


def parse_altbeacon(data: bytes) -> str | None:
    if not data.startswith(b"\xbe\xac"):
        data = b"\xbe\xac" + data
    if len(data) < 24:
        return None
    major = int.from_bytes(data[20:22], "big")
    minor = int.from_bytes(data[22:24], "big")
    return f"{_uuid(data[4:20])}:{major}:{minor}"


def parse_eddystone_uid(data: bytes) -> str | None:
    if len(data) != 20 or data[0] != 0x00:
        return None
    return f"{data[2:12].hex()}:{data[12:18].hex()}"


def parse_eddystone_tlm(data: bytes) -> dict[str, int] | None:
    if len(data) < 14 or data[0] != 0x20:
        return None
    return {
        "battery_mv": int.from_bytes(data[2:4], "big"),
        "temperature_mc": int.from_bytes(data[4:6], "big", signed=True) * 1000,
        "frames": int.from_bytes(data[6:10], "big"),
    }


def identify(
    manufacturer_data: dict[int, bytes], service_data: dict[str, bytes]
) -> str | None:
    apple = manufacturer_data.get(APPLE_COMPANY)
    if apple is not None:
        token = parse_ibeacon(apple)
        if token is not None:
            return token
    alt = manufacturer_data.get(ALTBEACON_COMPANY)
    if alt is not None:
        token = parse_altbeacon(alt)
        if token is not None:
            return token
    service = service_data.get(EDDYSTONE_SERVICE)
    if service is not None:
        return parse_eddystone_uid(service)
    return None


@dataclass(frozen=True)
class Reading:
    token: str
    rssi: float


def readings(
    manufacturer_data: dict[int, bytes],
    service_data: dict[str, bytes],
    rssi: int | None,
) -> list[Reading]:
    token = identify(manufacturer_data, service_data)
    if token is None or rssi is None:
        return []
    return [Reading(token, float(rssi))]
