import logging
import subprocess
from collections.abc import Callable
from pathlib import Path

from hub.proxy import nginx_config
from hub.services.assets import sync_directory
from hub.services.generation import write_text
from hub.trust import Certificate

LOG = logging.getLogger(__name__)

ROOT = Path("/var/lib/echotrace")
CONFIG = Path("/etc/echotrace")
NGINX_RUNTIME = Path("/run/echotrace-nginx")
WEB_SOCKET = Path("/run/echotrace-web/web.sock")
SYSTEM_JOURNAL = "error_log syslog:server=unix:/dev/log,nohostname notice;"
Check = Callable[[Path], bool]


def hub_config(root: Path) -> str:
    transport = root / "transport"
    current = transport / "current"
    proxy = nginx_config(
        NGINX_RUNTIME, WEB_SOCKET,
        Certificate(current / "staff/leaf.pem", current / "staff/leaf.key"),
        transport / "broker-ca.pem", node_crl=transport / "node-revocations.pem",
    )
    return f"user www-data echotrace-proxy;\n{SYSTEM_JOURNAL}\n{proxy}"


def nginx_accepts(path: Path) -> bool:
    result = subprocess.run(
        ["/usr/sbin/nginx", "-t", "-q", "-c", str(path)], check=False, timeout=30,
        stdin=subprocess.DEVNULL, capture_output=True,
    )
    return result.returncode == 0


def refresh(root: Path = ROOT, configs: Path = CONFIG, accepts: Check = nginx_accepts) -> bool:
    if not (root / "transport/current").exists():
        return False
    target = configs / "nginx.conf"
    text = hub_config(root)
    try:
        if target.read_text() == text:
            return False
    except OSError:
        pass
    candidate = configs / "nginx.conf.new"
    write_text(candidate, text, mode=0o644)
    if not accepts(candidate):
        candidate.unlink(missing_ok=True)
        LOG.warning("The new web server settings were refused, so the hub keeps its old ones.")
        return False
    candidate.replace(target)
    sync_directory(configs)
    return True


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    try:
        if refresh():
            LOG.info("Rewrote the web server settings for this version.")
    except (OSError, ValueError, subprocess.SubprocessError):
        LOG.exception("The web server settings could not be rewritten; the old ones stay.")


if __name__ == "__main__":
    main()
