import asyncio
from datetime import datetime, timezone
import json
import logging

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.realtime import realtime_broker
from app.database.session import SessionLocal
from app.models.comando_dispositivo import ComandoDispositivo
from app.mqtt.client import mqtt_service
from app.schemas.motor import ComandoDispositivoOut
from app.services.device_service import check_stale_devices
from app.services.motor_service import check_timed_out_commands

logger = logging.getLogger(__name__)


def flush_pending_outbox_once(db: Session) -> int:
    """Publica comandos PENDING na tabela comandos_dispositivo (padrao Transactional Outbox)."""
    if not mqtt_service.is_connected:
        return 0

    pending = list(
        db.scalars(
            select(ComandoDispositivo)
            .where(ComandoDispositivo.status == "PENDING")
            .order_by(ComandoDispositivo.criado_em.asc(), ComandoDispositivo.id.asc())
            .limit(20)
        )
    )
    if not pending:
        return 0

    published_count = 0
    for cmd in pending:
        payload_str = json.dumps(cmd.payload_json, ensure_ascii=False)
        cmd.tentativas += 1
        ok = mqtt_service.publish(cmd.topic, payload_str, qos=1, retain=False)
        now = datetime.now(timezone.utc)
        if ok:
            cmd.status = "PUBLISHED"
            cmd.published_at = now
            cmd.atualizado_em = now
            db.commit()
            db.refresh(cmd)
            published_count += 1

            cmd_out = ComandoDispositivoOut.model_validate(cmd)
            cmd_out.numero_op = cmd.ordem.numero_op if cmd.ordem else None
            realtime_broker.publish("motor.command", cmd_out.model_dump(mode="json"))
            logger.info(
                "Outbox command published via MQTT (awaiting device ACK)",
                extra={"command_id": cmd.command_id, "device_id": cmd.device_id},
            )
        else:
            cmd.atualizado_em = now
            if cmd.tentativas >= 10:
                cmd.status = "FAILED"
                cmd.ack_message = "Falha ao publicar comando no broker MQTT apos 10 tentativas."
            db.commit()
    return published_count


async def run_background_workers(stop_event: asyncio.Event) -> None:
    settings = get_settings()
    poll_interval = max(0.5, settings.outbox_poll_interval_seconds)
    monitor_ticks = 0

    logger.info("Background outbox & monitor worker started")
    while not stop_event.is_set():
        db = SessionLocal()
        try:
            flush_pending_outbox_once(db)
            monitor_ticks += 1
            if monitor_ticks >= 5:
                monitor_ticks = 0
                check_stale_devices(db)
                check_timed_out_commands(db)
        except Exception:
            db.rollback()
            logger.exception("Error inside background worker iteration")
        finally:
            db.close()

        try:
            await asyncio.wait_for(stop_event.wait(), timeout=poll_interval)
        except asyncio.TimeoutError:
            pass
    logger.info("Background outbox & monitor worker stopped")
