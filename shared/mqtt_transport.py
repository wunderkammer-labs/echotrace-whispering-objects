import ssl
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from pathlib import Path
from queue import Full, Queue
from threading import Event
from typing import cast

from paho.mqtt import client as mqtt
from paho.mqtt.enums import CallbackAPIVersion
from paho.mqtt.packettypes import PacketTypes
from paho.mqtt.properties import Properties
from paho.mqtt.reasoncodes import ReasonCode

from shared.incidents import record
from shared.mqtt_topics import MAX_PAYLOAD

packet_properties = cast(Callable[[int], Properties], Properties)


@dataclass(frozen=True)
class BrokerCredentials:
    host: str
    port: int
    ca: Path
    certificate: Path
    key: Path


class BrokerLink:
    def __init__(
        self,
        identity: str,
        credentials: BrokerCredentials,
        subscriptions: Iterable[str],
    ) -> None:
        self.credentials = credentials
        self.subscriptions = [(path, 1) for path in subscriptions]
        self.incoming: Queue[tuple[str, bytes, bool]] = Queue(256)
        self.connected = Event()
        self.client = mqtt.Client(
            CallbackAPIVersion.VERSION2,
            client_id=identity,
            protocol=mqtt.MQTTv5,
        )
        tls = ssl.create_default_context(cafile=str(credentials.ca))
        tls.minimum_version = ssl.TLSVersion.TLSv1_2
        tls.load_cert_chain(str(credentials.certificate), str(credentials.key))
        self.client.tls_set_context(tls)
        self.client.max_inflight_messages_set(16)
        self.client.max_queued_messages_set(128)
        self.client.reconnect_delay_set(min_delay=1, max_delay=15)
        self.client.on_connect = self._connected
        self.client.on_connect_fail = self._unreachable
        self.client.on_disconnect = self._disconnected
        self.client.on_message = self._received

    def _connected(
        self,
        client: mqtt.Client,
        userdata: object,
        flags: mqtt.ConnectFlags,
        reason: ReasonCode,
        properties: Properties | None,
    ) -> None:
        if not reason.is_failure:
            if self.subscriptions:
                client.subscribe(self.subscriptions)
            self.connected.set()
            record("broker", "broker_connected", "ok")
        else:
            record("broker", "broker_refused", "failed", reason=str(reason), repeats=True)

    def _unreachable(self, client: mqtt.Client, userdata: object) -> None:
        record("broker", "broker_unreachable", "failed", repeats=True)

    def _disconnected(
        self,
        client: mqtt.Client,
        userdata: object,
        flags: mqtt.DisconnectFlags,
        reason: ReasonCode,
        properties: Properties | None,
    ) -> None:
        self.connected.clear()
        record(
            "broker", "broker_disconnected", "failed" if reason.is_failure else "ok",
            reason=str(reason),
        )

    def replace_subscriptions(self, paths: Iterable[str]) -> None:
        subscriptions = [(path, 1) for path in paths]
        if subscriptions == self.subscriptions:
            return
        old = set(self.subscriptions)
        new = set(subscriptions)
        self.subscriptions = subscriptions
        if self.connected.is_set():
            if removed := sorted(path for path, _ in old - new):
                self.client.unsubscribe(removed)
            if added := sorted(new - old):
                self.client.subscribe(added)

    def _received(self, client: mqtt.Client, userdata: object, message: mqtt.MQTTMessage) -> None:
        if len(message.payload) <= MAX_PAYLOAD:
            try:
                self.incoming.put_nowait(
                    (message.topic, bytes(message.payload), bool(message.retain))
                )
            except Full:
                record(
                    "broker", "message_dropped", "lost", reason="queue_full", repeats=True,
                    topic=message.topic,
                )
        else:
            record(
                "broker", "message_dropped", "lost", reason="too_large", repeats=True,
                topic=message.topic, bytes=len(message.payload),
            )

    def start(self) -> None:
        properties = packet_properties(PacketTypes.CONNECT)
        properties.SessionExpiryInterval = 0
        properties.MaximumPacketSize = MAX_PAYLOAD + 256
        self.client.connect_async(
            self.credentials.host,
            self.credentials.port,
            keepalive=10,
            clean_start=True,
            properties=properties,
        )
        self.client.loop_start()

    def publish(self, path: str, payload: bytes, qos: int) -> None:
        if not self.connected.is_set():
            raise ConnectionError("Broker is unavailable")
        props = packet_properties(PacketTypes.PUBLISH)
        props.MessageExpiryInterval = 2 if path.endswith("/lease/reply") else 30
        result = self.client.publish(path, payload, qos=qos, retain=False, properties=props)
        if result.rc != mqtt.MQTT_ERR_SUCCESS:
            raise ConnectionError("Cannot queue broker publication")

    def close(self) -> None:
        self.client.disconnect()
        self.client.loop_stop()
