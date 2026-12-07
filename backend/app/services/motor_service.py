from datetime import datetime, timedelta, timezone
import logging
from typing import Any
import uuid

from fastapi import status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.errors import AppError
from app.core.config import get_settings
from app.core.realtime import realtime_broker
from app.models.comando_dispositivo import ComandoDispositivo
from app.models.ordem_producao import OrdemProducao
from app.mqtt.topics import topic_motor_commands, topic_motor_config_set
from app.schemas.motor import (
    ComandoDispositivoOut,
    MotorConfigStateOut,
    MotorConfigUpdateRequest,
    MotorStopRequest,
)
from app.services.device_service import touch_device

logger = logging.getLogger(__name__)


def _serialize_command(cmd: ComandoDispositivo, numero_op: str | None = None) -> ComandoDispositivoOut:
    out = ComandoDispositivoOut.model_validate(cmd)
    out.numero_op = numero_op or (cmd.ordem.numero_op if cmd.ordem else None)
    return out


def _next_config_version(db: Session, device_id: str) -> int:
    current = db.scalar(
        select(func.coalesce(func.max(ComandoDispositivo.config_version), 0)).where(
            ComandoDispositivo.device_id == device_id
        )
    )
    return int(current or 0) + 1


def build_motor_config_payload(
    command_id: str,
    device_id: str,
    config_version: int,
    op: OrdemProducao,
) -> dict[str, Any]:
    return {
        "schema_version": 1,
        "command_id": command_id,
        "device_id": device_id,
        "op_id": op.id,
        "numero_op": op.numero_op,
        "config_version": config_version,
        "issued_at": datetime.now(timezone.utc).isoformat(),
        "parameters": {
            "steps_per_revolution": op.motor_passos_por_volta,
            "microsteps": op.motor_microsteps,
            "speed": float(op.motor_velocidade) if op.motor_velocidade is not None else None,
            "acceleration": (
                float(op.motor_aceleracao) if op.motor_aceleracao is not None else None
            ),
            "direction": op.motor_sentido,
        },
    }


def enqueue_motor_config_for_op(
    db: Session,
    op: OrdemProducao,
    device_id: str | None = None,
    created_by_user_id: int | None = None,
    avoid_duplicate_for_same_params: bool = False,
) -> ComandoDispositivo | None:
    """Enfileira comando MOTOR_CONFIG na tabela Outbox (sem dar commit — chamador controla transacao)."""
    settings = get_settings()
    target_device = (device_id or settings.mqtt_default_motor_device_id).strip()
    next_version = _next_config_version(db, target_device)
    command_id = str(uuid.uuid4())
    payload = build_motor_config_payload(command_id, target_device, next_version, op)

    if avoid_duplicate_for_same_params:
        last_cmd = db.scalar(
            select(ComandoDispositivo)
            .where(
                ComandoDispositivo.op_id == op.id,
                ComandoDispositivo.device_id == target_device,
                ComandoDispositivo.command_type == "MOTOR_CONFIG",
                ComandoDispositivo.status.in_(("PENDING", "PUBLISHED", "APPLIED")),
            )
            .order_by(ComandoDispositivo.id.desc())
            .limit(1)
        )
        if last_cmd is not None and last_cmd.payload_json.get("parameters") == payload["parameters"]:
            return None

    cmd = ComandoDispositivo(
        command_id=command_id,
        op_id=op.id,
        device_id=target_device,
        config_version=next_version,
        command_type="MOTOR_CONFIG",
        topic=topic_motor_config_set(target_device),
        payload_json=payload,
        status="PENDING",
        tentativas=0,
        created_by_user_id=created_by_user_id,
    )
    db.add(cmd)
    return cmd


def _get_op_or_404(db: Session, op_id: int) -> OrdemProducao:
    op = db.scalar(select(OrdemProducao).where(OrdemProducao.id == op_id))
    if op is None:
        raise AppError(
            code="OP_NOT_FOUND",
            message="Ordem de producao nao encontrada.",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    return op


def resolve_motor_device_id_for_op(
    db: Session,
    op_id: int | None,
    device_id: str | None = None,
) -> str:
    if device_id and device_id.strip():
        return device_id.strip()
    if op_id is not None:
        last_cmd = db.scalar(
            select(ComandoDispositivo)
            .where(ComandoDispositivo.op_id == op_id)
            .order_by(ComandoDispositivo.id.desc())
            .limit(1)
        )
        if last_cmd is not None and last_cmd.device_id:
            return last_cmd.device_id
    return get_settings().mqtt_default_motor_device_id


def build_motor_stop_payload(
    command_id: str,
    device_id: str,
    config_version: int,
    reason: str,
    op: OrdemProducao | None = None,
) -> dict[str, Any]:
    return {
        "schema_version": 1,
        "command_id": command_id,
        "device_id": device_id,
        "op_id": op.id if op is not None else None,
        "numero_op": op.numero_op if op is not None else None,
        "config_version": config_version,
        "command": "STOP",
        "action": "STOP",
        "reason": reason,
        "issued_at": datetime.now(timezone.utc).isoformat(),
    }


def enqueue_motor_stop_command(
    db: Session,
    op: OrdemProducao | None = None,
    device_id: str | None = None,
    reason: str = "PARADA_MANUAL",
    created_by_user_id: int | None = None,
) -> ComandoDispositivo:
    """Enfileira comando MOTOR_STOP na tabela Outbox (sem commit — chamador controla transacao)."""
    target_device = resolve_motor_device_id_for_op(
        db, op_id=op.id if op is not None else None, device_id=device_id
    )
    next_version = _next_config_version(db, target_device)
    command_id = str(uuid.uuid4())
    payload = build_motor_stop_payload(
        command_id=command_id,
        device_id=target_device,
        config_version=next_version,
        reason=reason,
        op=op,
    )
    cmd = ComandoDispositivo(
        command_id=command_id,
        op_id=op.id if op is not None else None,
        device_id=target_device,
        config_version=next_version,
        command_type="MOTOR_STOP",
        topic=topic_motor_commands(target_device),
        payload_json=payload,
        status="PENDING",
        tentativas=0,
        created_by_user_id=created_by_user_id,
    )
    db.add(cmd)
    return cmd


def stop_motor_and_enqueue(
    db: Session,
    request: MotorStopRequest,
    user_id: int | None = None,
) -> ComandoDispositivo:
    op = _get_op_or_404(db, request.op_id) if request.op_id is not None else None
    cmd = enqueue_motor_stop_command(
        db=db,
        op=op,
        device_id=request.device_id,
        reason=request.reason.strip(),
        created_by_user_id=user_id,
    )
    db.commit()
    db.refresh(cmd)

    cmd_out = _serialize_command(cmd, op.numero_op if op is not None else None)
    realtime_broker.publish("motor.command", cmd_out.model_dump(mode="json"))
    logger.info(
        "Motor STOP command persisted and queued for publish",
        extra={"command_id": cmd.command_id, "device_id": cmd.device_id},
    )
    return cmd


def update_motor_config_and_enqueue(
    db: Session,
    request: MotorConfigUpdateRequest,
    user_id: int | None = None,
) -> tuple[OrdemProducao, ComandoDispositivo]:
    op = _get_op_or_404(db, request.op_id)
    if op.status in ("CONCLUIDA", "CANCELADA"):
        raise AppError(
            code="OP_CLOSED",
            message="Nao e permitido alterar parametros do motor para uma OP concluida ou cancelada.",
            status_code=status.HTTP_409_CONFLICT,
        )

    op.motor_passos_por_volta = request.motor_passos_por_volta
    op.motor_microsteps = request.motor_microsteps
    op.motor_velocidade = request.motor_velocidade
    op.motor_aceleracao = request.motor_aceleracao
    op.motor_sentido = request.motor_sentido
    op.atualizada_em = datetime.now(timezone.utc)

    cmd = enqueue_motor_config_for_op(
        db=db,
        op=op,
        device_id=request.device_id,
        created_by_user_id=user_id,
        avoid_duplicate_for_same_params=False,
    )
    assert cmd is not None

    db.commit()
    db.refresh(op)
    db.refresh(cmd)

    cmd_out = _serialize_command(cmd, op.numero_op)
    realtime_broker.publish("motor.command", cmd_out.model_dump(mode="json"))
    logger.info(
        "Motor config persisted and queued for publish",
        extra={"command_id": cmd.command_id, "device_id": cmd.device_id},
    )
    return op, cmd


def process_motor_ack(
    db: Session,
    device_id: str,
    payload: dict[str, Any],
) -> ComandoDispositivo | None:
    command_id = payload.get("command_id")
    if not isinstance(command_id, str) or not command_id.strip():
        logger.warning("Motor ACK missing command_id", extra={"device_id": device_id})
        return None

    touch_device(
        db=db,
        device_id=device_id,
        status_value="ONLINE",
        status_origem="MOTOR_ACK",
        tipo_hint="MOTOR",
        payload=payload,
        commit=False,
    )

    cmd = db.scalar(
        select(ComandoDispositivo).where(ComandoDispositivo.command_id == command_id.strip())
    )
    if cmd is None:
        db.commit()
        logger.warning(
            "Received motor ACK for unknown command_id",
            extra={"command_id": command_id, "device_id": device_id},
        )
        return None

    raw_status = str(payload.get("status", "")).strip().upper()
    if raw_status in ("APPLIED", "OK", "SUCCESS"):
        new_status = "APPLIED"
    elif raw_status in ("REJECTED", "ERROR", "FAILED"):
        new_status = "REJECTED"
    else:
        db.commit()
        logger.warning(
            "Motor ACK with unrecognized status: %s",
            raw_status,
            extra={"command_id": command_id, "device_id": device_id},
        )
        return None

    # Idempotencia: se ja esta em estado final igual, nao sobrescreve
    if cmd.status == new_status:
        db.commit()
        return cmd

    now = datetime.now(timezone.utc)
    cmd.status = new_status
    cmd.acked_at = now
    cmd.atualizado_em = now
    ack_msg = payload.get("message") or payload.get("detail")
    if payload.get("physical_actuation_enabled") is False:
        suffix = " (acionamento fisico desabilitado por trava de seguranca no firmware)"
        ack_msg = f"{ack_msg}{suffix}" if ack_msg else f"Configuracao validada{suffix}"
    cmd.ack_message = str(ack_msg)[:500] if ack_msg else None

    db.commit()
    db.refresh(cmd)

    numero_op = cmd.ordem.numero_op if cmd.ordem else None
    cmd_out = _serialize_command(cmd, numero_op)
    realtime_broker.publish("motor.command", cmd_out.model_dump(mode="json"))
    logger.info(
        "Motor command ACK processed: %s -> %s",
        cmd.command_id,
        cmd.status,
        extra={"command_id": cmd.command_id, "device_id": device_id},
    )
    return cmd


def check_timed_out_commands(db: Session) -> int:
    settings = get_settings()
    cutoff = datetime.now(timezone.utc) - timedelta(seconds=settings.motor_command_timeout_seconds)
    expired = list(
        db.scalars(
            select(ComandoDispositivo).where(
                ComandoDispositivo.status == "PUBLISHED",
                ComandoDispositivo.published_at.is_not(None),
                ComandoDispositivo.published_at < cutoff,
            )
        )
    )
    if not expired:
        return 0

    now = datetime.now(timezone.utc)
    for cmd in expired:
        cmd.status = "TIMEOUT"
        cmd.ack_message = (
            f"Sem confirmacao (ACK) do dispositivo '{cmd.device_id}' apos "
            f"{settings.motor_command_timeout_seconds}s."
        )
        cmd.atualizado_em = now

    db.commit()
    for cmd in expired:
        db.refresh(cmd)
        numero_op = cmd.ordem.numero_op if cmd.ordem else None
        realtime_broker.publish(
            "motor.command",
            _serialize_command(cmd, numero_op).model_dump(mode="json"),
        )
        logger.warning(
            "Motor command timed out awaiting device ACK",
            extra={"command_id": cmd.command_id, "device_id": cmd.device_id},
        )
    return len(expired)


def get_motor_config_state(
    db: Session,
    op_id: int | None = None,
    device_id: str | None = None,
) -> MotorConfigStateOut:
    settings = get_settings()
    target_device = device_id or settings.mqtt_default_motor_device_id

    op: OrdemProducao | None = None
    if op_id is not None:
        op = _get_op_or_404(db, op_id)
    else:
        op = db.scalar(
            select(OrdemProducao)
            .where(OrdemProducao.status == "EM_ANDAMENTO")
            .order_by(OrdemProducao.atualizada_em.desc())
            .limit(1)
        )

    cmd_stmt = select(ComandoDispositivo)
    if op is not None:
        cmd_stmt = cmd_stmt.where(ComandoDispositivo.op_id == op.id)
    elif device_id:
        cmd_stmt = cmd_stmt.where(ComandoDispositivo.device_id == target_device)

    last_cmd = db.scalar(cmd_stmt.order_by(ComandoDispositivo.id.desc()).limit(1))

    return MotorConfigStateOut(
        op_id=op.id if op else None,
        numero_op=op.numero_op if op else None,
        device_id=last_cmd.device_id if last_cmd else target_device,
        motor_passos_por_volta=op.motor_passos_por_volta if op else None,
        motor_microsteps=op.motor_microsteps if op else None,
        motor_velocidade=op.motor_velocidade if op else None,
        motor_aceleracao=op.motor_aceleracao if op else None,
        motor_sentido=op.motor_sentido if op else None,
        ultimo_comando=_serialize_command(last_cmd, op.numero_op if op else None)
        if last_cmd
        else None,
    )


def list_commands(
    db: Session,
    op_id: int | None = None,
    device_id: str | None = None,
    limit: int = 50,
) -> list[ComandoDispositivoOut]:
    stmt = select(ComandoDispositivo)
    if op_id is not None:
        stmt = stmt.where(ComandoDispositivo.op_id == op_id)
    if device_id:
        stmt = stmt.where(ComandoDispositivo.device_id == device_id)
    cmds = list(db.scalars(stmt.order_by(ComandoDispositivo.id.desc()).limit(limit)))
    return [_serialize_command(c) for c in cmds]


def get_command_by_id(db: Session, command_id: str) -> ComandoDispositivoOut:
    cmd = db.scalar(
        select(ComandoDispositivo).where(ComandoDispositivo.command_id == command_id)
    )
    if cmd is None:
        raise AppError(
            code="COMMAND_NOT_FOUND",
            message="Comando de dispositivo nao encontrado.",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    return _serialize_command(cmd)
