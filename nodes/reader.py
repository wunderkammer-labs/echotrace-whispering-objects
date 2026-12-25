from typing import Protocol

from shared.incidents import record


class Reader(Protocol):
    def poll(self) -> str | None: ...

    def close(self) -> None: ...


class FakeReader:
    def __init__(self) -> None:
        self.tag: str | None = None

    def poll(self) -> str | None:
        return self.tag

    def close(self) -> None:
        pass


class RecoveringReader:
    def __init__(self, config: dict[str, object]) -> None:
        self.config = config
        self.device: Reader | None = None
        self.fault = False

    def poll(self) -> str | None:
        try:
            if self.device is None:
                self.device = open_reader(self.config)
            tag = self.device.poll()
        except (ImportError, OSError, ValueError) as error:
            record("reader", "reader_failed", "failed", error=error, repeats=True)
            self.fault = True
            self.close()
            return None
        if self.fault:
            record("reader", "reader_recovered", "ok")
        self.fault = False
        return tag

    def close(self) -> None:
        if self.device is not None:
            device, self.device = self.device, None
            device.close()


class Pn532Reader:
    def __init__(self, i2c_bus: int = 1) -> None:
        from pn532pi import Pn532, Pn532I2c, pn532  # type: ignore[import-not-found]

        self._baud = pn532.PN532_MIFARE_ISO14443A_106KBPS
        chip = Pn532(Pn532I2c(i2c_bus))
        chip.begin()
        chip.setPassiveActivationRetries(0xFF)
        chip.SAMConfig()
        self._chip = chip

    def poll(self) -> str | None:
        found, uid = self._chip.readPassiveTargetID(self._baud, timeout=50)
        return None if not found else uid.hex()

    def close(self) -> None:
        pass


def _number(value: object, fallback: int) -> int:
    if value is None:
        return fallback
    if type(value) is not int:
        raise ValueError("Invalid reader setting")
    return value


def open_reader(config: dict[str, object]) -> Reader:
    device = config.get("device")
    if device == "fake":
        return FakeReader()
    if device != "pn532":
        raise ValueError("Unknown reader device")
    return Pn532Reader(_number(config.get("i2c_bus"), 1))
