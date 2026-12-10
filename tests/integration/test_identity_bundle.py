import shutil
from pathlib import Path

import pytest

from hub.identity_bundle import BundleError, NodeRecord, create, load, read
from hub.trust import Certificate, issuer

pytestmark = [
    pytest.mark.slow,
    pytest.mark.skipif(shutil.which("age") is None, reason="age is not installed"),
]

PASSPHRASE = "correct horse battery staple fixture"


def identity(tmp_path: Path) -> tuple[Path, Certificate, Certificate]:
    root = tmp_path / "identity"
    root.mkdir(parents=True)
    staff = issuer(root / "staff", "fixture staff issuer")
    broker = issuer(root / "broker", "fixture broker issuer")
    (root / "ssh_host_ed25519_key").write_bytes(b"fixture host key")
    (root / "recovery-authorized-keys").write_bytes(b"ssh-ed25519 fixture recovery key")
    return root, staff, broker


def test_bundle_round_trip_preserves_trust_and_records(tmp_path: Path) -> None:
    root, staff, broker = identity(tmp_path)
    output = tmp_path / "recovery.age"
    nodes = [
        NodeRecord("node-02", "whisper", "2.0.0", "credential-2", False),
        NodeRecord("node-03", "whisper", "2.0.0", "credential-3", True),
    ]
    sealed = create(root, nodes, ["node-03"], output, PASSPHRASE, created_ms=1_700_000_000_000)

    assert output.stat().st_mode & 0o777 == 0o600
    assert sealed["created_ms"] == 1_700_000_000_000
    records = sealed["nodes"]
    assert isinstance(records, list)
    assert [record["id"] for record in records] == ["node-02", "node-03"]
    assert sealed["revocations"] == ["node-03"]

    destination = tmp_path / "restored"
    assert load(output, destination, PASSPHRASE) == sealed
    for path in root.rglob("*"):
        if path.is_file():
            copy = destination / "identity" / path.relative_to(root)
            assert copy.read_bytes() == path.read_bytes()
            assert copy.stat().st_mode & 0o777 == 0o600
    assert (destination / "identity/staff/issuer.key").read_bytes() == staff.key.read_bytes()
    restored_broker = destination / "identity/broker/issuer.pem"
    assert restored_broker.read_bytes() == broker.certificate.read_bytes()
    assert not (destination / "identity/notes.txt").exists()


def test_bundle_refuses_a_wrong_passphrase_and_tampering(tmp_path: Path) -> None:
    root, _, _ = identity(tmp_path)
    output = tmp_path / "recovery.age"
    create(root, [], [], output, PASSPHRASE, created_ms=1)

    with pytest.raises(BundleError):
        read(output, "not the passphrase")

    tampered = bytearray(output.read_bytes())
    tampered[-1] ^= 0xFF
    output.write_bytes(bytes(tampered))
    with pytest.raises(BundleError):
        read(output, PASSPHRASE)


def test_bundle_requires_complete_trust_and_an_empty_destination(tmp_path: Path) -> None:
    root, _, _ = identity(tmp_path)
    (root / "ssh_host_ed25519_key").unlink()
    with pytest.raises(BundleError, match="incomplete"):
        create(root, [], [], tmp_path / "incomplete.age", PASSPHRASE)
    assert not (tmp_path / "incomplete.age").exists()

    (root / "ssh_host_ed25519_key").write_bytes(b"fixture host key")
    output = tmp_path / "recovery.age"
    create(root, [], [], output, PASSPHRASE)
    busy = tmp_path / "busy"
    busy.mkdir()
    (busy / "existing").write_text("keep")
    with pytest.raises(BundleError, match="not empty"):
        load(output, busy, PASSPHRASE)
    assert (busy / "existing").read_text() == "keep"
