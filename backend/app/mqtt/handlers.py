from datetime import datetime
import json
import logging
from typing import Any, Callable

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.mqtt.topics import extract_device_id_from_topic, topic_event_ack
from app.services.device_service import touch_device
from app.services.motor_service import process_motor_ack
from app.services.producao_service import process_mqtt_production_metric
from app.services.rfid_service import process_rfid_read

logger = logging.getLogger(__name__)


def _parse_iso_datetime(raw: Any) -> datetime | None:
    if not isinstance(raw, str) or not raw.strip():
        return None
    try:
        return datetime.fromisoformat(raw.strip().replace("Z", "+00:00"))
    except ValueError:
        return None


def _parse_json_object(payload_text: str) -> dict[str, Any] | None:
    try:
        parsed = json.loads(payload_text)
        return parsed if isinstance(parsed, dict) else None
    except json.JSONDecodeError:
        return None


def handle_mqtt_message(
    db: Session,
    topic: str,
    payload_bytes: bytes,
    publish_fn: Callable[[str, str, int, bool], bool] | None = None,
) -> None:
    settings = get_settings()
    try:
        payload_text = payload_bytes.decode("utf-8").strip()
    except UnicodeDecodeError:
        logger.warning("Received non-UTF8 MQTT payload on topic %s", topic)
        return

    if not payload_text:
        return

    # 1. Compatibilidade com topico RFID legado do firmware atual (UID bruto)
    legacy_topic = settings.mqtt_legacy_rfid_topic.strip()
    if legacy_topic and topic == legacy_topic:
        data = _parse_json_object(payload_text)
        if data is not None:
            raw_uid = str(
                data.get("uid_hex")
                or (data.get("payload", {}) if isinstance(data.get("payload"), dict) else {}).get("uid_hex", "")
            )
            device_id = str(data.get("device_id") or settings.mqtt_legacy_rfid_device_id)
            message_id = data.get("message_id")
            boot_id = data.get("boot_id")
            seq = data.get("sequence_number")
            process_rfid_read(
                db=db,
                device_id=device_id,
                raw_uid=raw_uid,
                topic=topic,
                message_id=str(message_id) if message_id else None,
                boot_id=str(boot_id) if boot_id else None,
                sequence_number=int(seq) if isinstance(seq, int) else None,
                occurred_at=_parse_iso_datetime(data.get("occurred_at")),
                legacy_mode=not bool(message_id),
            )
        else:
            process_rfid_read(
                db=db,
                device_id=settings.mqtt_legacy_rfid_device_id,
                raw_uid=payload_text,
                topic=topic,
                legacy_mode=True,
            )
        return

    # 2. Topicos oficiais: producao/dispositivos/{device_id}/{subtopic}
    device_id, subtopic = extract_device_id_from_topic(topic)
    if not device_id or not subtopic:
        logger.debug("Ignoring unrecognized MQTT topic: %s", topic)
        return

    if subtopic == "availability":
        lowered = payload_text.lower()
        data = _parse_json_object(payload_text)
        if data is not None:
            state_str = str(data.get("status", data.get("state", ""))).strip().lower()
        else:
            state_str = lowered

        if state_str in ("online", "connected", "up"):
            touch_device(
                db=db,
                device_id=device_id,
                status_value="ONLINE",
                status_origem="AVAILABILITY",
                payload=data or {"availability": "online"},
            )
        elif state_str in ("offline", "disconnected", "down"):
            touch_device(
                db=db,
                device_id=device_id,
                status_value="OFFLINE",
                status_origem="LWT",
                payload=data or {"availability": "offline"},
            )
        return

    if subtopic == "status":
        data = _parse_json_object(payload_text) or {"raw": payload_text}
        boot_id = data.get("boot_id")
        seq = data.get("sequence_number")
        tipo_hint = None
        if data.get("motor_physical_enabled") is not None or data.get("capabilities"):
            caps = data.get("capabilities", [])
            if isinstance(caps, list) and "rfid" in caps and "motor" in caps:
                tipo_hint = "HIBRIDO"
        touch_device(
            db=db,
            device_id=device_id,
            status_value="ONLINE",
            status_origem="HEARTBEAT",
            tipo_hint=tipo_hint,
            boot_id=str(boot_id) if boot_id is not None else None,
            sequence_number=int(seq) if isinstance(seq, int) else None,
            payload=data,
        )
        return

    data = _parse_json_object(payload_text)
    if data is None:
        logger.warning(
            "Expected JSON object on topic %s",
            topic,
            extra={"device_id": device_id},
        )
        return

    if subtopic == "eventos":
        event_type = str(data.get("event_type", "")).strip().lower()
        msg_device_id = str(data.get("device_id") or device_id).strip()
        boot_id = data.get("boot_id")
        seq = data.get("sequence_number")
        message_id = data.get("message_id")

        if event_type in ("ping", "heartbeat"):
            touch_device(
                db=db,
                device_id=msg_device_id,
                status_value="ONLINE",
                status_origem="PING",
                tipo_hint="RFID" if "rfid" in msg_device_id.lower() else None,
                boot_id=str(boot_id) if boot_id is not None else None,
                sequence_number=int(seq) if isinstance(seq, int) else None,
                payload=data.get("payload") if isinstance(data.get("payload"), dict) else data,
            )
            return

        if event_type in ("rfid.read", "rfid_read", "rfid"):
            inner = data.get("payload") if isinstance(data.get("payload"), dict) else data
            raw_uid = str(inner.get("uid_hex") or inner.get("uid") or "")
            evento, _cmd, duplicate = process_rfid_read(
                db=db,
                device_id=msg_device_id,
                raw_uid=raw_uid,
                topic=topic,
                message_id=str(message_id) if message_id else None,
                boot_id=str(boot_id) if boot_id is not None else None,
                sequence_number=int(seq) if isinstance(seq, int) else None,
                occurred_at=_parse_iso_datetime(data.get("occurred_at")),
                legacy_mode=False,
            )
            # Confirmacao de aplicacao (ACK) conforme docs_backend.pdf secao 6.8
            if publish_fn and message_id:
                ack_payload = {
                    "schema_version": 1,
                    "message_id": str(message_id),
                    "device_id": msg_device_id,
                    "status": "processed" if (evento is not None or duplicate) else "rejected",
                    "duplicate": duplicate,
                    "resultado": evento.resultado if evento else None,
                    "op_id": evento.op_id if evento else None,
                }
                publish_fn(
                    topic_event_ack(msg_device_id),
                    json.dumps(ack_payload, ensure_ascii=False),
                    1,
                    False,
                )
            return

        logger.warning(
            "Unsupported event_type '%s' on topic %s",
            event_type,
            topic,
            extra={"device_id": msg_device_id},
        )
        return

    if subtopic == "metricas":
        process_mqtt_production_metric(db=db, device_id=device_id, topic=topic, envelope=data)
        return

    if subtopic == "config/ack":
        process_motor_ack(db=db, device_id=device_id, payload=data)
        return
