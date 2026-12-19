import json
import socket
from pathlib import Path

from hub.services.generation import write_text
from shared.mqtt_topics import NODE_ID, RESERVED_IDS, ROLES

ROOT = Path("/var/lib/echotrace")
CONFIG = Path("/etc/echotrace/node.json")
CARD = Path("/boot/firmware/echotrace-object")


def configure(root: Path, card: Path, config_file: Path, hostname: str) -> None:
    if config_file.is_file():
        return
    if not NODE_ID.fullmatch(hostname) or hostname in RESERVED_IDS | {"echotrace"}:
        raise ValueError("Give the object its own hostname in Raspberry Pi Imager.")
    if not (card / "hub.crt").is_file() or not (card / "join-code").is_file():
        raise ValueError(
            "This object card has not been prepared at the hub. "
            "Run prepare-object on the hub first."
        )
    role_file = card / "role"
    role = role_file.read_text(encoding="ascii").strip() if role_file.is_file() else "whisper"
    if role not in ROLES:
        raise ValueError("Prepare the object card with a supported role.")
    state = root / "node"
    settings = {
        "host": "echotrace.local", "port": 8883, "ca": str(state / "broker-ca.pem"),
        "certificate": str(state / "client.pem"), "key": str(state / "client.key"),
    }
    write_text(state / "hub.crt", (card / "hub.crt").read_text(encoding="ascii"), mode=0o644)
    write_text(state / "join-code", (card / "join-code").read_text(encoding="ascii"), mode=0o640)
    audio: dict[str, str] = {"device": "sounddevice"}
    if role == "mystery":
        audio["name"] = "usb"
    config: dict[str, object] = {
        "node_id": hostname, "cache": str(state / "content"), "update_root": str(root),
        "role": role, "audio": audio,
        "join": {"hub_ca": str(state / "hub.crt"), "code_file": str(state / "join-code")},
        "broker": settings,
        "media": {"base_url": "https://echotrace.local:8443", "ca": str(state / "hub.crt"),
                  "certificate": settings["certificate"], "key": settings["key"]},
    }
    if role == "mystery":
        config["reader"] = {"device": "pn532", "i2c_bus": 1}
    else:
        config["sensor"] = {"device": "vl53l1x", "i2c_bus": 1, "address": 41}
        config["light"] = {"device": "gpiozero", "red_pin": 12, "green_pin": 13, "blue_pin": 26}
    write_text(config_file, json.dumps(config), mode=0o644)
    (card / "join-code").unlink()


def main() -> None:
    configure(ROOT, CARD, CONFIG, socket.gethostname().split(".", 1)[0])


if __name__ == "__main__":
    main()
