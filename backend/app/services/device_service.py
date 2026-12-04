from datetime import datetime, timedelta, timezone
import logging
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.realtime import realtime_broker
from app.models.dispositivo import Dispositivo
from app.schemas.motor import DispositivoOut

logger = logging.getLogger(__name__)


def infer_device_type(device_id: str, hint: str | None = None) -> str:
    if hint in ("RFID", "PRODUCAO", "MOTOR", "HIBRIDO"):
        return hint
    lowered = device_id.lower()
    if "rfid" in lowered and "motor" in lowered:
        return "HIBRIDO"
    if "rfid" in lowered:
        return "RFID"
    if "motor" in lowered:
        return "MOTOR"
    if "prod" in lowered:
        return "PRODUCAO"
    return "DESCONHECIDO"


def touch_device(
    db: Session,
    device_id: str,
    status_value: str = "ONLINE",
    status_origem: str = "HEARTBEAT",
    tipo_hint: str | None = None,
    boot_id: str | None = None,
    sequence_number: int | None = None,
    payload: dict[str, Any] | None = None,
    commit: bool = True,
) -> Dispositivo:
    now = datetime.now(timezone.utc)
    device = db.scalar(select(Dispositivo).where(Dispositivo.device_id == device_id))
    previous_status = device.status if device else None

    if device is None:
        device = Dispositivo(
            device_id=device_id,
            tipo=infer_device_type(device_id, tipo_hint),
            status=status_value,
            status_origem=status_origem,
            last_seen_at=now if status_value == "ONLINE" else None,
            last_boot_id=boot_id,
            last_sequence_number=sequence_number,
            ultimo_payload=payload,
        )
        db.add(device)
    else:
        if tipo_hint and device.tipo == "DESCONHECIDO":
            device.tipo = infer_device_type(device_id, tipo_hint)
        elif tipo_hint and device.tipo != tipo_hint and tipo_hint in ("RFID", "MOTOR", "PRODUCAO"):
            if {device.tipo, tipo_hint} <= {"RFID", "MOTOR", "PRODUCAO"} and device.tipo != "HIBRIDO":
                device.tipo = "HIBRIDO"

        # Sequence gap detection (docs_backend.pdf section 6.7)
        if (
            boot_id is not None
            and sequence_number is not None
            and device.last_boot_id == boot_id
            and device.last_sequence_number is not None
        ):
            if sequence_number > device.last_sequence_number + 1:
                logger.warning(
                    "Sequence gap detected for device %s (expected %s, got %s)",
                    device_id,
                    device.last_sequence_number + 1,
                    sequence_number,
                    extra={"device_id": device_id},
                )
            if sequence_number > device.last_sequence_number:
                device.last_sequence_number = sequence_number
        elif boot_id is not None and boot_id != device.last_boot_id:
            device.last_boot_id = boot_id
            device.last_sequence_number = sequence_number
        elif sequence_number is not None and (
            device.last_sequence_number is None or sequence_number > device.last_sequence_number
        ):
            device.last_sequence_number = sequence_number

        device.status = status_value
        device.status_origem = status_origem
        if status_value == "ONLINE":
            device.last_seen_at = now
        if payload is not None:
            device.ultimo_payload = payload
        device.atualizado_em = now

    if commit:
        db.commit()
        db.refresh(device)

    if previous_status != status_value:
        logger.info(
            "Device status transition: %s (%s -> %s via %s)",
            device_id,
            previous_status or "NEW",
            status_value,
            status_origem,
            extra={"device_id": device_id},
        )
        if commit:
            realtime_broker.publish(
                "device.status",
                DispositivoOut.model_validate(device).model_dump(mode="json"),
            )

    return device


def check_stale_devices(db: Session) -> int:
    settings = get_settings()
    cutoff = datetime.now(timezone.utc) - timedelta(seconds=settings.device_offline_timeout_seconds)
    stale = list(
        db.scalars(
            select(Dispositivo).where(
                Dispositivo.status == "ONLINE",
                Dispositivo.last_seen_at.is_not(None),
                Dispositivo.last_seen_at < cutoff,
            )
        )
    )
    if not stale:
        return 0

    now = datetime.now(timezone.utc)
    for device in stale:
        device.status = "OFFLINE"
        device.status_origem = "HEARTBEAT_TIMEOUT"
        device.atualizado_em = now

    db.commit()
    for device in stale:
        db.refresh(device)
        logger.warning(
            "Device marked OFFLINE due to heartbeat timeout: %s",
            device.device_id,
            extra={"device_id": device.device_id},
        )
        realtime_broker.publish(
            "device.status",
            DispositivoOut.model_validate(device).model_dump(mode="json"),
        )
    return len(stale)


def list_devices(db: Session) -> list[Dispositivo]:
    return list(db.scalars(select(Dispositivo).order_by(Dispositivo.device_id.asc())))


def get_device_by_id(db: Session, device_id: str) -> Dispositivo | None:
    return db.scalar(select(Dispositivo).where(Dispositivo.device_id == device_id))
