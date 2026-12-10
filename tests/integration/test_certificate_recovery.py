import subprocess
import time
from pathlib import Path

import pytest

from hub.renewal import rotate_leaves, select_leaves
from hub.trust import Certificate, issuer, leaf

pytestmark = pytest.mark.slow


def verify(ca: Certificate, cert: Path, at: int) -> subprocess.CompletedProcess[bytes]:
    return subprocess.run(
        [
            "openssl",
            "verify",
            "-attime",
            str(at),
            "-CAfile",
            str(ca.certificate),
            "-verify_hostname",
            "echotrace.local",
            str(cert),
        ],
        capture_output=True,
        timeout=5,
        check=False,
    )


def test_expired_or_untrusted_certificate_fails_and_rollback_preserves_trust(
    tmp_path: Path,
) -> None:
    staff = issuer(tmp_path / "staff-ca", "fixture staff issuer")
    broker = issuer(tmp_path / "broker-ca", "fixture broker issuer")
    root = tmp_path / "leaves"
    original = root / "original"
    original.mkdir(parents=True)
    server = leaf(original / "staff", "echotrace.local", staff, server=True)
    leaf(original / "broker", "echotrace.local", broker, server=True)
    select_leaves(root, original)
    now = int(time.time())
    injected = verify(staff, server.certificate, now + 63072000)
    assert injected.returncode != 0 and b"expired" in injected.stderr
    assert verify(broker, server.certificate, now).returncode != 0

    observed: list[str] = []

    def verify_reload() -> None:
        chosen = (root / "current").resolve()
        observed.append(chosen.name)
        if chosen != original.resolve():
            raise OSError("Fixture reload failed")

    with pytest.raises(OSError, match="reload"):
        rotate_leaves(root, staff, broker, verify_reload)
    assert len(observed) == 2 and observed[-1] == "original"
    assert verify(staff, root / "current/staff/leaf.pem", now + 2).returncode == 0
    rotate_leaves(root, staff, broker, lambda: None)
    assert (root / "current").resolve() != original.resolve()
    assert verify(staff, root / "current/staff/leaf.pem", now + 2).returncode == 0
