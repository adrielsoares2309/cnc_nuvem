from datetime import datetime, timedelta, timezone
import logging
import uuid

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.realtime import realtime_broker
from app.models.comando_dispositivo import ComandoDispositivo
from app.models.evento_rfid import EventoRfid
from app.models.mensagem_processada import MensagemProcessada
from app.models.ordem_producao import OrdemProducao
from app.schemas.common import normalize_uid_rfid
from app.schemas.motor import ComandoDispositivoOut
from app.schemas.ordem_producao import OrdemProducaoOut
from app.schemas.rfid import CurrentProcessOut, EventoRfidOut, RfidLookupOut
from app.services.device_service import touch_device
from app.services.motor_service import enqueue_motor_config_for_op
from app.services.op_service import calculate_op_metrics, has_motor_parameters

logger = logging.getLogger(__name__)


def _serialize_rfid_event(ev: EventoRfid, op: OrdemProducao | None = None) -> EventoRfidOut:
    out = EventoRfidOut.model_validate(ev)
    target_op = op or ev.ordem
    if target_op is not None:
        out.numero_op = target_op.numero_op
        out.produto = target_op.produto
    return out


def process_rfid_read(
    db: Session,
    device_id: str,
    raw_uid: str,
    topic: str,
    message_id: str | None = None,
    boot_id: str | None = None,
    sequence_number: int | None = None,
    occurred_at: datetime | None = None,
    legacy_mode: bool = False,
) -> tuple[EventoRfid | None, ComandoDispositivo | None, bool]:
    """
    Processa leitura RFID de forma atomica e idempotente.
    Retorna (evento_rfid, comando_motor_enfileirado, duplicada).
    """
    settings = get_settings()
    try:
        uid_norm = normalize_uid_rfid(raw_uid)
    except ValueError as exc:
        logger.warning(
            "Invalid RFID UID received: %s",
            exc,
            extra={"device_id": device_id, "message_id": message_id},
        )
        return None, None, False

    if not uid_norm:
        return None, None, False

    now = datetime.now(timezone.utc)

    # Modo legado (topico sem message_id): aplica janela curta de deduplicacao
    if legacy_mode and not message_id:
        cutoff = now - timedelta(seconds=settings.rfid_dedup_window_seconds)
        recent = db.scalar(
            select(EventoRfid)
            .where(
                EventoRfid.device_id == device_id,
                EventoRfid.uid_rfid == uid_norm,
                EventoRfid.received_at >= cutoff,
            )
            .order_by(EventoRfid.id.desc())
            .limit(1)
        )
        if recent is not None:
            logger.info(
                "Duplicate legacy RFID read suppressed within %ss window",
                settings.rfid_dedup_window_seconds,
                extra={"device_id": device_id},
            )
            return None, None, True
        message_id = f"legacy-{uuid.uuid4()}"

    effective_msg_id = message_id or str(uuid.uuid4())

    # 1. Registra idempotencia na mesma transacao do efeito de negocio
    db.add(
        MensagemProcessada(
            message_id=effective_msg_id,
            device_id=device_id,
            boot_id=boot_id,
            sequence_number=sequence_number,
            topic=topic,
            event_type="rfid.read",
        )
    )
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        logger.info(
            "Duplicate MQTT RFID message ignored",
            extra={"device_id": device_id, "message_id": effective_msg_id},
        )
        return None, None, True

    # 2. Atualiza status do dispositivo na mesma transacao
    device = touch_device(
        db=db,
        device_id=device_id,
        status_value="ONLINE",
        status_origem="RFID_EVENT",
        tipo_hint="RFID",
        boot_id=boot_id,
        sequence_number=sequence_number,
        payload={"uid_hex": uid_norm},
        commit=False,
    )

    # 3. Consulta OP associada ao UID normalizado
    op = db.scalar(select(OrdemProducao).where(OrdemProducao.uid_rfid == uid_norm))
    queued_cmd: ComandoDispositivo | None = None
    op_status_changed = False

    if op is None:
        resultado = "TAG_NAO_CADASTRADA"
        detalhe = f"Tag RFID '{uid_norm}' nao possui ordem de producao associada."
        op_id = None
    elif op.status in ("CONCLUIDA", "CANCELADA"):
        resultado = "OP_INCOMPATIVEL"
        detalhe = (
            f"OP '{op.numero_op}' encontra-se no estado '{op.status}' e nao permite execucao."
        )
        op_id = op.id
    else:
        resultado = "OP_IDENTIFICADA"
        op_id = op.id
        if op.status == "PENDENTE":
            op.status = "EM_ANDAMENTO"
            op.atualizada_em = now
            op_status_changed = True
            detalhe = f"OP '{op.numero_op}' identificada via RFID e iniciada (EM_ANDAMENTO)."
        else:
            detalhe = f"OP '{op.numero_op}' identificada via RFID (ja EM_ANDAMENTO)."

        # Se a OP possui parametros de motor, enfileira envio seguro via Outbox sem duplicidade
        if has_motor_parameters(op):
            queued_cmd = enqueue_motor_config_for_op(
                db=db,
                op=op,
                device_id=None,
                created_by_user_id=None,
                avoid_duplicate_for_same_params=True,
            )

    evento = EventoRfid(
        message_id=effective_msg_id,
        device_id=device_id,
        uid_rfid=uid_norm,
        op_id=op_id,
        resultado=resultado,
        detalhe=detalhe,
        occurred_at=occurred_at,
        received_at=now,
    )
    db.add(evento)
    db.commit()

    db.refresh(evento)
    db.refresh(device)
    if op is not None:
        db.refresh(op)
    if queued_cmd is not None:
        db.refresh(queued_cmd)

    # 4. Notifica clientes SSE apenas apos persistencia confirmada
    event_out = _serialize_rfid_event(evento, op)
    current_process = get_current_process(db)
    realtime_broker.publish(
        "rfid.read",
        {
            "evento": event_out.model_dump(mode="json"),
            "processo_atual": current_process.model_dump(mode="json"),
        },
    )
    if op_status_changed and op is not None:
        realtime_broker.publish("op.updated", OrdemProducaoOut.model_validate(op).model_dump(mode="json"))
    if queued_cmd is not None:
        cmd_out = ComandoDispositivoOut.model_validate(queued_cmd)
        cmd_out.numero_op = op.numero_op if op else None
        realtime_broker.publish("motor.command", cmd_out.model_dump(mode="json"))

    logger.info(
        "RFID event processed: uid=%s resultado=%s op=%s",
        uid_norm,
        resultado,
        op.numero_op if op else None,
        extra={"device_id": device_id, "message_id": effective_msg_id, "event_type": "rfid.read"},
    )
    return evento, queued_cmd, False


def list_rfid_events(
    db: Session,
    uid_rfid: str | None = None,
    device_id: str | None = None,
    op_id: int | None = None,
    limit: int = 50,
) -> list[EventoRfidOut]:
    stmt = select(EventoRfid)
    if uid_rfid:
        norm = normalize_uid_rfid(uid_rfid)
        if norm:
            stmt = stmt.where(EventoRfid.uid_rfid == norm)
    if device_id:
        stmt = stmt.where(EventoRfid.device_id == device_id)
    if op_id is not None:
        stmt = stmt.where(EventoRfid.op_id == op_id)

    events = list(db.scalars(stmt.order_by(EventoRfid.received_at.desc(), EventoRfid.id.desc()).limit(limit)))
    return [_serialize_rfid_event(ev) for ev in events]


def lookup_rfid(db: Session, raw_uid: str) -> RfidLookupOut:
    norm = normalize_uid_rfid(raw_uid)
    if not norm:
        return RfidLookupOut(uid_rfid=raw_uid, associada=False)
    op = db.scalar(select(OrdemProducao).where(OrdemProducao.uid_rfid == norm))
    if op is None:
        return RfidLookupOut(uid_rfid=norm, associada=False)
    return RfidLookupOut(
        uid_rfid=norm,
        associada=True,
        ordem=OrdemProducaoOut.model_validate(op),
        metricas=calculate_op_metrics(db, op),
    )


def get_current_process(db: Session) -> CurrentProcessOut:
    last_event = db.scalar(
        select(EventoRfid).order_by(EventoRfid.received_at.desc(), EventoRfid.id.desc()).limit(1)
    )
    if last_event is None:
        return CurrentProcessOut(estado="AGUARDANDO_LEITURA")

    op = last_event.ordem
    if last_event.resultado == "TAG_NAO_CADASTRADA" or op is None:
        return CurrentProcessOut(
            estado="TAG_NAO_CADASTRADA",
            evento_rfid=_serialize_rfid_event(last_event),
        )

    # Reavalia estado real atual da OP no banco
    estado = (
        "OP_INCOMPATIVEL"
        if (last_event.resultado == "OP_INCOMPATIVEL" or op.status in ("CONCLUIDA", "CANCELADA"))
        else "OP_IDENTIFICADA"
    )
    metricas = calculate_op_metrics(db, op)
    last_cmd = db.scalar(
        select(ComandoDispositivo)
        .where(ComandoDispositivo.op_id == op.id)
        .order_by(ComandoDispositivo.id.desc())
        .limit(1)
    )
    cmd_dict = None
    if last_cmd is not None:
        cmd_out = ComandoDispositivoOut.model_validate(last_cmd)
        cmd_out.numero_op = op.numero_op
        cmd_dict = cmd_out.model_dump(mode="json")

    return CurrentProcessOut(
        estado=estado,
        evento_rfid=_serialize_rfid_event(last_event, op),
        ordem=OrdemProducaoOut.model_validate(op),
        metricas=metricas,
        ultimo_comando_motor=cmd_dict,
    )
