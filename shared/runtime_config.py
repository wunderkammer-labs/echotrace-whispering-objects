import json
from pathlib import Path

from shared.mqtt_topics import fields, integer, named
from shared.mqtt_transport import BrokerCredentials


def read_config(path: Path) -> dict[str, object]:
    return fields(json.loads(path.read_text(encoding="utf-8")))


def broker_config(value: object) -> BrokerCredentials:
    cfg = fields(value)
    return BrokerCredentials(
        named(cfg.get("host")),
        integer(cfg.get("port"), minimum=1, maximum=65535),
        *(Path(named(cfg.get(key), maximum=4096)) for key in ("ca", "certificate", "key")),
    )
