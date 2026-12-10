from nodes.beacons import (
    APPLE_COMPANY,
    EDDYSTONE_SERVICE,
    identify,
    parse_altbeacon,
    parse_eddystone_tlm,
    parse_eddystone_uid,
    parse_ibeacon,
    readings,
)

UID = bytes.fromhex("00112233445566778899aabbccddeeff")
TOKEN = "00112233-4455-6677-8899-aabbccddeeff:1:2"


def test_an_ibeacon_advertisement_yields_a_token() -> None:
    data = b"\x02\x15" + UID + b"\x00\x01" + b"\x00\x02" + b"\xc5"
    assert parse_ibeacon(data) == TOKEN
    assert identify({APPLE_COMPANY: data}, {}) == TOKEN


def test_a_malformed_apple_advertisement_is_ignored() -> None:
    assert parse_ibeacon(b"\x02\x15" + UID) is None
    assert identify({APPLE_COMPANY: b"\x02\x15"}, {}) is None


def test_an_altbeacon_advertisement_yields_a_token() -> None:
    data = b"\xbe\xac" + b"\x00\x11" + UID + b"\x00\x01" + b"\x00\x02" + b"\xc5"
    assert parse_altbeacon(data) == TOKEN
    assert parse_altbeacon(data[2:]) == TOKEN


def test_an_eddystone_uid_yields_a_token() -> None:
    data = b"\x00\x00" + bytes(range(10)) + bytes(range(6)) + b"\x00\x00"
    assert parse_eddystone_uid(data) == "00010203040506070809:" + bytes(range(6)).hex()
    assert identify({}, {EDDYSTONE_SERVICE: data}) is not None


def test_an_eddystone_tlm_reports_its_sensors() -> None:
    data = b"\x20\x00" + (3000).to_bytes(2, "big") + (210).to_bytes(2, "big")
    data += (7).to_bytes(4, "big") + (9).to_bytes(4, "big")
    tlm = parse_eddystone_tlm(data)
    assert tlm == {"battery_mv": 3000, "temperature_mc": 210_000, "frames": 7}


def test_a_reading_needs_both_an_identity_and_a_strength() -> None:
    data = b"\x02\x15" + UID + b"\x00\x01" + b"\x00\x02" + b"\xc5"
    assert [reading.token for reading in readings({APPLE_COMPANY: data}, {}, -60)] == [TOKEN]
    assert readings({APPLE_COMPANY: data}, {}, None) == []
    assert readings({}, {}, -60) == []
