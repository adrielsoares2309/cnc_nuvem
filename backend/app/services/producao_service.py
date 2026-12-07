from datetime import datetime, timedelta, timezone
import logging
from typing import Any
import uuid

from fastapi import status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.errors import AppError
from app.core.realtime import realtime_broker
from app.models.evento_parada import EventoParada
from app.models.mensagem_processada import MensagemProcessada
from app.models.ordem_producao import OrdemProducao
from app.models.resultado_producao import ResultadoProducao
from app.schemas.producao import (
    EventoParadaClose,
    EventoParadaCreate,
    EventoParadaOut,
    ResultadoProducaoCreate,
    ResultadoProducaoOut,
)
from app.services.device_service import touch_device
from app.services.op_service import calculate_op_metrics, get_op_by_id

logger = logging.getLogger(__name__)


def create_production_result(
    db: Session,
    op_id: int,
    data: ResultadoProducaoCreate,
) -> ResultadoProducao:
    op = get_op_by_id(db, op_id)
    if op.status == "CANCELADA":
        raise AppError(
            code="OP_CANCELLED",
            message="Nao e permitido registrar resultados para uma OP cancelada.",
            status_code=status.HTTP_409_CONFLICT,
        )

    res = ResultadoProducao(
        op_id=op.id,
        inicio_periodo=data.inicio_periodo,
        fim_periodo=data.fim_periodo,
        quantidade_aprovada=data.quantidade_aprovada,
        quantidade_refugada=data.quantidade_refugada,
        tempo_produtivo_segundos=data.tempo_produtivo_segundos,
    )
    db.add(res)
    db.commit()
    db.refresh(res)

    metrics = calculate_op_metrics(db, op)
    realtime_broker.publish(
        "production.updated",
        {
            "resultado": ResultadoProducaoOut.model_validate(res).model_dump(mode="json"),
            "metricas": metrics.model_dump(mode="json"),
        },
    )
    return res


def process_mqtt_production_metric(
    db: Session,
    device_id: str,
    topic: str,
    envelope: dict[str, Any],
) -> tuple[ResultadoProducao | None, bool]:
    """Processa metrica incremental de producao via MQTT com idempotencia transacional."""
    message_id = envelope.get("message_id")
    boot_id = envelope.get("boot_id")
    sequence_number = envelope.get("sequence_number")
    payload = envelope.get("payload")
    if not isinstance(payload, dict):
        logger.warning("Invalid production metric payload", extra={"device_id": device_id})
        return None, False

    effective_msg_id = str(message_id) if message_id else str(uuid.uuid4())

    db.add(
        MensagemProcessada(
            message_id=effective_msg_id,
            device_id=device_id,
            boot_id=str(boot_id) if boot_id is not None else None,
            sequence_number=int(sequence_number) if isinstance(sequence_number, int) else None,
            topic=topic,
            event_type=str(envelope.get("event_type", "production.metric")),
        )
    )
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        logger.info(
            "Duplicate production metric ignored",
            extra={"device_id": device_id, "message_id": effective_msg_id},
        )
        return None, True

    touch_device(
        db=db,
        device_id=device_id,
        status_value="ONLINE",
        status_origem="PRODUCTION_METRIC",
        tipo_hint="PRODUCAO",
        boot_id=str(boot_id) if boot_id is not None else None,
        sequence_number=int(sequence_number) if isinstance(sequence_number, int) else None,
        payload=payload,
        commit=False,
    )

    op_id_raw = payload.get("op_id")
    numero_op_raw = payload.get("numero_op")
    op: OrdemProducao | None = None
    if isinstance(op_id_raw, int):
        op = db.scalar(select(OrdemProducao).where(OrdemProducao.id == op_id_raw))
    elif isinstance(numero_op_raw, str):
        op = db.scalar(select(OrdemProducao).where(OrdemProducao.numero_op == numero_op_raw))
    else:
        op = db.scalar(
            select(OrdemProducao)
            .where(OrdemProducao.status == "EM_ANDAMENTO")
            .order_by(OrdemProducao.atualizada_em.desc())
            .limit(1)
        )

    if op is None or op.status in ("CONCLUIDA", "CANCELADA"):
        db.commit()
        logger.warning(
            "Production metric received without eligible active OP",
            extra={"device_id": device_id, "message_id": effective_msg_id},
        )
        return None, False

    metric_type = str(payload.get("metric_type", "")).strip().lower()
    value = payload.get("value", 0)
    try:
        int_value = int(value)
    except (TypeError, ValueError):
        db.rollback()
        logger.warning("Non-integer metric value ignored", extra={"device_id": device_id})
        return None, False

    if int_value < 0:
        db.rollback()
        logger.warning("Negative metric value rejected", extra={"device_id": device_id})
        return None, False

    now = datetime.now(timezone.utc)
    occurred_raw = envelope.get("occurred_at")
    fim_periodo = now
    if isinstance(occurred_raw, str):
        try:
            fim_periodo = datetime.fromisoformat(occurred_raw.replace("Z", "+00:00"))
        except ValueError:
            fim_periodo = now
    inicio_periodo = fim_periodo - timedelta(seconds=1)

    aprovada = 0
    refugada = 0
    tempo_prod = 0

    if metric_type in ("good_count_delta", "approved_delta"):
        aprovada = int_value
    elif metric_type in ("scrap_count_delta", "refugo_delta"):
        refugada = int_value
    elif metric_type in ("productive_time_delta", "tempo_produtivo_segundos"):
        tempo_prod = int_value
    elif metric_type == "period_result":
        aprovada = int(payload.get("quantidade_aprovada", 0))
        refugada = int(payload.get("quantidade_refugada", 0))
        tempo_prod = int(payload.get("tempo_produtivo_segundos", 0))
        if aprovada < 0 or refugada < 0 or tempo_prod < 0:
            db.rollback()
            return None, False
    else:
        db.commit()
        logger.warning(
            "Unsupported metric_type received: %s",
            metric_type,
            extra={"device_id": device_id, "message_id": effective_msg_id},
        )
        return None, False

    res = ResultadoProducao(
        op_id=op.id,
        inicio_periodo=inicio_periodo,
        fim_periodo=fim_periodo,
        quantidade_aprovada=aprovada,
        quantidade_refugada=refugada,
        tempo_produtivo_segundos=tempo_prod,
    )
    db.add(res)
    db.commit()
    db.refresh(res)

    metrics = calculate_op_metrics(db, op)
    realtime_broker.publish(
        "production.updated",
        {
            "resultado": ResultadoProducaoOut.model_validate(res).model_dump(mode="json"),
            "metricas": metrics.model_dump(mode="json"),
        },
    )
    return res, False


def list_production_results(
    db: Session,
    op_id: int | None = None,
    limit: int = 100,
) -> list[ResultadoProducaoOut]:
    stmt = select(ResultadoProducao)
    if op_id is not None:
        stmt = stmt.where(ResultadoProducao.op_id == op_id)
    rows = list(
        db.scalars(
            stmt.order_by(ResultadoProducao.inicio_periodo.desc(), ResultadoProducao.id.desc()).limit(limit)
        )
    )
    return [ResultadoProducaoOut.model_validate(r) for r in rows]


def create_stop_event(
    db: Session,
    data: EventoParadaCreate,
    user_id: int | None = None,
) -> EventoParada:
    from app.schemas.motor import ComandoDispositivoOut
    from app.services.motor_service import enqueue_motor_stop_command

    op = get_op_by_id(db, data.op_id)
    if op.status in ("CONCLUIDA", "CANCELADA"):
        raise AppError(
            code="OP_CLOSED",
            message="Nao e permitido registrar parada em uma OP concluida ou cancelada.",
            status_code=status.HTTP_409_CONFLICT,
        )

    inicio = data.inicio_parada or datetime.now(timezone.utc)
    if data.fim_parada is not None and data.fim_parada <= inicio:
        raise AppError(
            code="INVALID_STOP_PERIOD",
            message="fim_parada deve ser posterior a inicio_parada.",
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
        )

    parada = EventoParada(
        op_id=op.id,
        inicio_parada=inicio,
        fim_parada=data.fim_parada,
        motivo=data.motivo,
        observacao=data.observacao,
    )
    db.add(parada)

    stop_cmd = None
    if data.fim_parada is None:
        stop_cmd = enqueue_motor_stop_command(
            db=db,
            op=op,
            device_id=None,
            reason=f"PARADA_{data.motivo}",
            created_by_user_id=user_id,
        )

    db.commit()
    db.refresh(parada)
    if stop_cmd is not None:
        db.refresh(stop_cmd)

    realtime_broker.publish(
        "stop.updated",
        EventoParadaOut.model_validate(parada).model_dump(mode="json"),
    )
    if stop_cmd is not None:
        cmd_out = ComandoDispositivoOut.model_validate(stop_cmd)
        cmd_out.numero_op = op.numero_op
        realtime_broker.publish("motor.command", cmd_out.model_dump(mode="json"))
    return parada


def close_stop_event(
    db: Session,
    stop_id: int,
    data: EventoParadaClose,
) -> EventoParada:
    parada = db.scalar(select(EventoParada).where(EventoParada.id == stop_id))
    if parada is None:
        raise AppError(
            code="STOP_NOT_FOUND",
            message="Evento de parada nao encontrado.",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    if parada.fim_parada is not None:
        raise AppError(
            code="STOP_ALREADY_CLOSED",
            message="Este evento de parada ja foi encerrado.",
            status_code=status.HTTP_409_CONFLICT,
        )

    fim = data.fim_parada or datetime.now(timezone.utc)
    if fim <= parada.inicio_parada:
        raise AppError(
            code="INVALID_STOP_PERIOD",
            message="Horario de termino da parada deve ser posterior ao inicio.",
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
        )

    parada.fim_parada = fim
    if data.observacao is not None:
        parada.observacao = data.observacao
    db.commit()
    db.refresh(parada)

    realtime_broker.publish(
        "stop.updated",
        EventoParadaOut.model_validate(parada).model_dump(mode="json"),
    )
    return parada


def list_stop_events(
    db: Session,
    op_id: int | None = None,
    motivo: str | None = None,
    only_open: bool = False,
    limit: int = 100,
) -> list[EventoParadaOut]:
    stmt = select(EventoParada)
    if op_id is not None:
        stmt = stmt.where(EventoParada.op_id == op_id)
    if motivo:
        stmt = stmt.where(EventoParada.motivo == motivo)
    if only_open:
        stmt = stmt.where(EventoParada.fim_parada.is_(None))
    rows = list(
        db.scalars(
            stmt.order_by(EventoParada.inicio_parada.desc(), EventoParada.id.desc()).limit(limit)
        )
    )
    return [EventoParadaOut.model_validate(r) for r in rows]
