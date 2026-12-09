from dataclasses import dataclass
from queue import Queue
from threading import Lock


@dataclass(frozen=True)
class Message:
    topic: str
    payload: bytes


class MemoryBroker:
    def __init__(self) -> None:
        self.subscriptions: dict[Queue[Message], tuple[str, ...]] = {}
        self.lock = Lock()

    def subscribe(self, topic_filter: str) -> Queue[Message]:
        parts = tuple(topic_filter.split("/"))
        if not topic_filter or any(
            ("+" in part and part != "+")
            or ("#" in part and (part != "#" or index != len(parts) - 1))
            for index, part in enumerate(parts)
        ):
            raise ValueError("Invalid topic filter")
        inbox: Queue[Message] = Queue()
        with self.lock:
            self.subscriptions[inbox] = parts
        return inbox

    def unsubscribe(self, inbox: Queue[Message]) -> None:
        with self.lock:
            self.subscriptions.pop(inbox, None)

    def publish(self, topic: str, payload: bytes) -> None:
        if not topic or "+" in topic or "#" in topic:
            raise ValueError("Invalid publish topic")
        message = Message(topic, payload)
        levels = topic.split("/")
        with self.lock:
            for inbox, topic_filter in self.subscriptions.items():
                if matches(topic_filter, levels):
                    inbox.put(message)


def matches(topic_filter: tuple[str, ...], levels: list[str]) -> bool:
    if levels[0].startswith("$") and topic_filter[0] in ("+", "#"):
        return False
    for index, part in enumerate(topic_filter):
        if part == "#":
            return True
        if index >= len(levels) or (part != "+" and part != levels[index]):
            return False
    return len(topic_filter) == len(levels)
