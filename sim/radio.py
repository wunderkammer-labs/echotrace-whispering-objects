from dataclasses import dataclass
from queue import Queue


@dataclass(frozen=True)
class BeaconSighting:
    beacon: str
    rssi: int


class BeaconRadio:
    def __init__(self) -> None:
        self.sightings: Queue[BeaconSighting] = Queue()

    def transmit(self, beacon: str, rssi: int) -> None:
        self.sightings.put(BeaconSighting(beacon, rssi))
