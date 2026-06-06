"""MQTT broker connectivity checks for the EchoTrace hub."""
from __future__ import annotations

import logging
import socket

from .config_loader import HubConfig

LOGGER = logging.getLogger(__name__)


def check_mqtt_connection(host: str, port: int, timeout: float = 3.0) -> bool:
    """Attempt a non-blocking TCP connection to the MQTT broker.

    Returns True if the broker is reachable on the given host/port within
    the specified timeout window, False otherwise.
    """
    sock: socket.socket | None = None
    try:
        sock = socket.create_connection((host, port), timeout=timeout)
        return True
    except (socket.timeout, socket.gaierror, OSError):
        return False
    finally:
        if sock is not None:
            sock.close()


def get_mqtt_status(config: HubConfig) -> dict:
    """Return a structured status dict for the MQTT broker.

    The result contains ``connected``, ``broker`` (as ``host:port``), and an
    optional ``error`` message when connectivity fails.
    """
    broker_ref = f"{config.broker_host}:{config.broker_port}"
    reachable = check_mqtt_connection(config.broker_host, config.broker_port)
    if reachable:
        return {
            "connected": True,
            "broker": broker_ref,
            "error": None,
        }
    LOGGER.warning("MQTT broker at %s is not reachable.", broker_ref)
    return {
        "connected": False,
        "broker": broker_ref,
        "error": f"Cannot reach MQTT broker at {broker_ref}",
    }


__all__ = ["check_mqtt_connection", "get_mqtt_status"]
