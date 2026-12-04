import logging
import threading
from typing import Any

import paho.mqtt.client as mqtt

from app.core.config import get_settings
from app.database.session import SessionLocal
from app.mqtt.handlers import handle_mqtt_message
from app.mqtt.topics import subscription_topics

logger = logging.getLogger(__name__)


class MqttService:
    def __init__(self) -> None:
        self._client: mqtt.Client | None = None
        self._connected = threading.Event()
        self._started = False
        self._lock = threading.Lock()

    @property
    def is_connected(self) -> bool:
        return self._connected.is_set()

    def start(self) -> None:
        settings = get_settings()
        if not settings.mqtt_enabled:
            logger.info("MQTT integration disabled via MQTT_ENABLED=false")
            return

        with self._lock:
            if self._started:
                return

            client = mqtt.Client(
                callback_api_version=mqtt.CallbackAPIVersion.VERSION2,
                client_id=settings.mqtt_client_id,
                protocol=mqtt.MQTTv311,
            )
            if settings.mqtt_username:
                client.username_pw_set(settings.mqtt_username, settings.mqtt_password or None)

            client.reconnect_delay_set(min_delay=1, max_delay=30)
            client.on_connect = self._on_connect
            client.on_disconnect = self._on_disconnect
            client.on_message = self._on_message

            try:
                client.connect_async(settings.mqtt_host, settings.mqtt_port, settings.mqtt_keepalive)
                client.loop_start()
                self._client = client
                self._started = True
                logger.info(
                    "MQTT client started (target %s:%s)",
                    settings.mqtt_host,
                    settings.mqtt_port,
                )
            except Exception:
                logger.exception("Failed to start MQTT client")

    def stop(self) -> None:
        with self._lock:
            if self._client is not None:
                try:
                    self._client.disconnect()
                    self._client.loop_stop()
                except Exception:
                    logger.exception("Error stopping MQTT client")
                finally:
                    self._client = None
                    self._started = False
                    self._connected.clear()
                    logger.info("MQTT client stopped")

    def publish(self, topic: str, payload: str, qos: int = 1, retain: bool = False) -> bool:
        client = self._client
        if client is None or not self._connected.is_set():
            return False
        try:
            info = client.publish(topic, payload=payload, qos=qos, retain=retain)
            info.wait_for_publish(timeout=5.0)
            return info.rc == mqtt.MQTT_ERR_SUCCESS
        except Exception:
            logger.exception("MQTT publish failed on topic %s", topic)
            return False

    def _on_connect(
        self,
        client: mqtt.Client,
        userdata: Any,
        flags: Any,
        reason_code: Any,
        properties: Any,
    ) -> None:
        if reason_code == 0 or getattr(reason_code, "is_failure", False) is False:
            self._connected.set()
            logger.info("Connected to MQTT broker")
            for topic, qos in subscription_topics():
                result, _mid = client.subscribe(topic, qos=qos)
                logger.info("Subscribed MQTT topic %s (qos=%s, rc=%s)", topic, qos, result)
        else:
            self._connected.clear()
            logger.error("MQTT connection refused: %s", reason_code)

    def _on_disconnect(
        self,
        client: mqtt.Client,
        userdata: Any,
        disconnect_flags: Any,
        reason_code: Any,
        properties: Any,
    ) -> None:
        self._connected.clear()
        logger.warning("Disconnected from MQTT broker: %s", reason_code)

    def _on_message(self, client: mqtt.Client, userdata: Any, msg: mqtt.MQTTMessage) -> None:
        db = SessionLocal()
        try:
            handle_mqtt_message(
                db=db,
                topic=msg.topic,
                payload_bytes=msg.payload,
                publish_fn=self.publish,
            )
        except Exception:
            db.rollback()
            logger.exception("Unhandled error processing MQTT message on topic %s", msg.topic)
        finally:
            db.close()


mqtt_service = MqttService()
