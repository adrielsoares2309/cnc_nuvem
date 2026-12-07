from datetime import datetime, timezone
from decimal import Decimal
import logging

from fastapi import status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.errors import AppError
from app.core.realtime import realtime_broker
from app.models.dispositivo import Dispositivo
from app.models.evento_parada import EventoParada
from app.models.ordem_producao import OrdemProducao
from app.models.resultado_producao import ResultadoProducao
from app.schemas.ordem_producao import OrdemProducaoCreate, OrdemProducaoOut, OrdemProducaoUpdate
from app.schemas.producao import OpMetricsOut, ParadaPorMotivoOut, ProductionSummaryOut

logger = logging.getLogger(__name__)


def get_op_by_id(db: Session, op_id: int) -> OrdemProducao:
    op = db.scalar(select(OrdemProducao).where(OrdemProducao.id == op_id))
    if op is None:
        raise AppError(
            code="OP_NOT_FOUND",
            message="Ordem de producao nao encontrada.",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    return op


def list_ops(
    db: Session,
    search: str | None = None,
    status_filter: str | None = None,
    uid_rfid: str | None = None,
    date_from: datetime | None = None,
    date_to: datetime | None = None,
    page: int = 1,
    page_size: int = 20,
) -> tuple[list[OrdemProducao], int]:
    stmt = select(OrdemProducao)
    count_stmt = select(func.count(OrdemProducao.id))

    if search:
        term = f"%{search.strip()}%"
        cond = (
            OrdemProducao.numero_op.ilike(term)
            | OrdemProducao.produto.ilike(term)
            | OrdemProducao.uid_rfid.ilike(term)
        )
        stmt = stmt.where(cond)
        count_stmt = count_stmt.where(cond)

    if status_filter:
        stmt = stmt.where(OrdemProducao.status == status_filter)
        count_stmt = count_stmt.where(OrdemProducao.status == status_filter)

    if uid_rfid:
        stmt = stmt.where(OrdemProducao.uid_rfid == uid_rfid)
        count_stmt = count_stmt.where(OrdemProducao.uid_rfid == uid_rfid)

    if date_from:
        stmt = stmt.where(OrdemProducao.criada_em >= date_from)
        count_stmt = count_stmt.where(OrdemProducao.criada_em >= date_from)

    if date_to:
        stmt = stmt.where(OrdemProducao.criada_em <= date_to)
        count_stmt = count_stmt.where(OrdemProducao.criada_em <= date_to)

    total = int(db.scalar(count_stmt) or 0)
    offset = (page - 1) * page_size
    items = list(
        db.scalars(stmt.order_by(OrdemProducao.criada_em.desc(), OrdemProducao.id.desc()).offset(offset).limit(page_size))
    )
    return items, total


def create_op(db: Session, data: OrdemProducaoCreate) -> OrdemProducao:
    existing_num = db.scalar(select(OrdemProducao).where(OrdemProducao.numero_op == data.numero_op))
    if existing_num is not None:
        raise AppError(
            code="OP_NUMBER_ALREADY_EXISTS",
            message=f"Ja existe uma ordem de producao com o numero '{data.numero_op}'.",
            status_code=status.HTTP_409_CONFLICT,
        )

    if data.uid_rfid:
        existing_uid = db.scalar(select(OrdemProducao).where(OrdemProducao.uid_rfid == data.uid_rfid))
        if existing_uid is not None:
            raise AppError(
                code="UID_RFID_ALREADY_ASSOCIATED",
                message=f"O UID RFID '{data.uid_rfid}' ja esta associado a OP '{existing_uid.numero_op}'.",
                status_code=status.HTTP_409_CONFLICT,
            )

    op = OrdemProducao(
        numero_op=data.numero_op,
        produto=data.produto,
        descricao=data.descricao,
        quantidade_planejada=data.quantidade_planejada,
        uid_rfid=data.uid_rfid,
        motor_passos_por_volta=data.motor_passos_por_volta,
        motor_microsteps=data.motor_microsteps,
        motor_velocidade=data.motor_velocidade,
        motor_aceleracao=data.motor_aceleracao,
        motor_sentido=data.motor_sentido,
        status="PENDENTE",
    )
    db.add(op)
    db.commit()
    db.refresh(op)

    realtime_broker.publish("op.created", OrdemProducaoOut.model_validate(op).model_dump(mode="json"))
    logger.info("OP created: %s", op.numero_op)
    return op


def update_op(
    db: Session,
    op_id: int,
    data: OrdemProducaoUpdate,
    user_id: int | None = None,
) -> OrdemProducao:
    from app.schemas.motor import ComandoDispositivoOut
    from app.services.motor_service import enqueue_motor_stop_command

    op = get_op_by_id(db, op_id)
    previous_status = op.status
    changes = data.model_dump(exclude_unset=True)

    if "status" in changes and changes["status"] is not None:
        new_status = changes["status"]
        if op.status in ("CONCLUIDA", "CANCELADA") and new_status != op.status:
            raise AppError(
                code="INVALID_STATUS_TRANSITION",
                message=f"Nao e permitido alterar o estado de uma OP ja {op.status}.",
                status_code=status.HTTP_409_CONFLICT,
            )

    target_status = changes.get("status", op.status)
    if target_status == "CONCLUIDA":
        # Ao concluir a OP, desvincula o UID RFID para permitir reutilizacao em novas OPs
        changes["uid_rfid"] = None
    elif "uid_rfid" in changes and changes["uid_rfid"] is not None:
        if op.status == "CANCELADA":
            raise AppError(
                code="OP_CLOSED",
                message="Nao e permitido associar tag RFID a uma OP cancelada.",
                status_code=status.HTTP_409_CONFLICT,
            )
        existing_uid = db.scalar(
            select(OrdemProducao).where(
                OrdemProducao.uid_rfid == changes["uid_rfid"],
                OrdemProducao.id != op.id,
            )
        )
        if existing_uid is not None:
            raise AppError(
                code="UID_RFID_ALREADY_ASSOCIATED",
                message=f"O UID RFID '{changes['uid_rfid']}' ja esta associado a OP '{existing_uid.numero_op}'.",
                status_code=status.HTTP_409_CONFLICT,
            )

    for key, value in changes.items():
        setattr(op, key, value)

    op.atualizada_em = datetime.now(timezone.utc)

    stop_cmd = None
    if previous_status != op.status and op.status in ("CONCLUIDA", "CANCELADA"):
        stop_cmd = enqueue_motor_stop_command(
            db=db,
            op=op,
            device_id=None,
            reason=f"OP_{op.status}",
            created_by_user_id=user_id,
        )

    db.commit()
    db.refresh(op)
    if stop_cmd is not None:
        db.refresh(stop_cmd)

    realtime_broker.publish("op.updated", OrdemProducaoOut.model_validate(op).model_dump(mode="json"))
    if stop_cmd is not None:
        cmd_out = ComandoDispositivoOut.model_validate(stop_cmd)
        cmd_out.numero_op = op.numero_op
        realtime_broker.publish("motor.command", cmd_out.model_dump(mode="json"))
    return op


def associate_rfid_to_op(db: Session, op_id: int, uid_rfid: str) -> OrdemProducao:
    op = get_op_by_id(db, op_id)
    if op.status in ("CONCLUIDA", "CANCELADA"):
        raise AppError(
            code="OP_CLOSED",
            message="Nao e permitido associar tag RFID a uma OP concluida ou cancelada.",
            status_code=status.HTTP_409_CONFLICT,
        )

    existing_uid = db.scalar(
        select(OrdemProducao).where(
            OrdemProducao.uid_rfid == uid_rfid,
            OrdemProducao.id != op.id,
        )
    )
    if existing_uid is not None:
        raise AppError(
            code="UID_RFID_ALREADY_ASSOCIATED",
            message=f"O UID RFID '{uid_rfid}' ja esta associado a OP '{existing_uid.numero_op}'.",
            status_code=status.HTTP_409_CONFLICT,
        )

    op.uid_rfid = uid_rfid
    op.atualizada_em = datetime.now(timezone.utc)
    db.commit()
    db.refresh(op)

    realtime_broker.publish("op.updated", OrdemProducaoOut.model_validate(op).model_dump(mode="json"))
    return op


def calculate_op_metrics(db: Session, op: OrdemProducao) -> OpMetricsOut:
    res_row = db.execute(
        select(
            func.coalesce(func.sum(ResultadoProducao.quantidade_aprovada), 0),
            func.coalesce(func.sum(ResultadoProducao.quantidade_refugada), 0),
            func.coalesce(func.sum(ResultadoProducao.tempo_produtivo_segundos), 0),
        ).where(ResultadoProducao.op_id == op.id)
    ).one()

    aprovada = int(res_row[0] or 0)
    refugada = int(res_row[1] or 0)
    total_produzido = aprovada + refugada
    tempo_produtivo = int(res_row[2] or 0)

    paradas_rows = db.execute(
        select(
            EventoParada.motivo,
            func.count(EventoParada.id),
            func.coalesce(
                func.sum(
                    func.extract("epoch", EventoParada.fim_parada - EventoParada.inicio_parada)
                ),
                0,
            ),
        )
        .where(EventoParada.op_id == op.id, EventoParada.fim_parada.is_not(None))
        .group_by(EventoParada.motivo)
        .order_by(
            func.coalesce(
                func.sum(
                    func.extract("epoch", EventoParada.fim_parada - EventoParada.inicio_parada)
                ),
                0,
            ).desc()
        )
    ).all()

    paradas_por_motivo: list[ParadaPorMotivoOut] = []
    tempo_parado_total = 0
    for motivo, qtd, secs in paradas_rows:
        secs_int = int(round(float(secs or 0)))
        tempo_parado_total += secs_int
        paradas_por_motivo.append(
            ParadaPorMotivoOut(
                motivo=motivo,
                quantidade_paradas=int(qtd),
                total_segundos=secs_int,
            )
        )

    paradas_abertas = int(
        db.scalar(
            select(func.count(EventoParada.id)).where(
                EventoParada.op_id == op.id, EventoParada.fim_parada.is_(None)
            )
        )
        or 0
    )

    atingimento_pct = (
        round((aprovada / op.quantidade_planejada) * 100.0, 2)
        if op.quantidade_planejada > 0
        else None
    )
    indice_refugo_pct = (
        round((refugada / total_produzido) * 100.0, 2) if total_produzido > 0 else None
    )
    tempo_ciclo_medio = (
        round(tempo_produtivo / total_produzido, 2) if total_produzido > 0 else None
    )

    return OpMetricsOut(
        op_id=op.id,
        numero_op=op.numero_op,
        produto=op.produto,
        status=op.status,
        quantidade_planejada=op.quantidade_planejada,
        quantidade_aprovada=aprovada,
        quantidade_refugada=refugada,
        quantidade_total=total_produzido,
        atingimento_pct=atingimento_pct,
        indice_refugo_pct=indice_refugo_pct,
        tempo_produtivo_segundos=tempo_produtivo,
        tempo_parado_segundos=tempo_parado_total,
        paradas_em_andamento=paradas_abertas,
        tempo_ciclo_medio_segundos=tempo_ciclo_medio,
        paradas_por_motivo=paradas_por_motivo,
    )


def calculate_production_summary(db: Session) -> ProductionSummaryOut:
    status_counts = dict(
        db.execute(
            select(OrdemProducao.status, func.count(OrdemProducao.id)).group_by(OrdemProducao.status)
        ).all()
    )
    planejada_total = int(
        db.scalar(select(func.coalesce(func.sum(OrdemProducao.quantidade_planejada), 0))) or 0
    )
    res_row = db.execute(
        select(
            func.coalesce(func.sum(ResultadoProducao.quantidade_aprovada), 0),
            func.coalesce(func.sum(ResultadoProducao.quantidade_refugada), 0),
            func.coalesce(func.sum(ResultadoProducao.tempo_produtivo_segundos), 0),
        )
    ).one()
    aprovada_total = int(res_row[0] or 0)
    refugada_total = int(res_row[1] or 0)
    produzida_total = aprovada_total + refugada_total
    tempo_produtivo_total = int(res_row[2] or 0)

    tempo_parado_total = int(
        round(
            float(
                db.scalar(
                    select(
                        func.coalesce(
                            func.sum(
                                func.extract(
                                    "epoch", EventoParada.fim_parada - EventoParada.inicio_parada
                                )
                            ),
                            0,
                        )
                    ).where(EventoParada.fim_parada.is_not(None))
                )
                or 0
            )
        )
    )
    paradas_abertas = int(
        db.scalar(select(func.count(EventoParada.id)).where(EventoParada.fim_parada.is_(None)))
        or 0
    )

    disp_total = int(db.scalar(select(func.count(Dispositivo.id))) or 0)
    disp_online = int(
        db.scalar(select(func.count(Dispositivo.id)).where(Dispositivo.status == "ONLINE")) or 0
    )

    indice_refugo_pct = (
        round((refugada_total / produzida_total) * 100.0, 2) if produzida_total > 0 else None
    )

    pendentes = int(status_counts.get("PENDENTE", 0))
    em_andamento = int(status_counts.get("EM_ANDAMENTO", 0))
    concluidas = int(status_counts.get("CONCLUIDA", 0))
    canceladas = int(status_counts.get("CANCELADA", 0))

    return ProductionSummaryOut(
        total_ops=pendentes + em_andamento + concluidas + canceladas,
        ops_pendentes=pendentes,
        ops_em_andamento=em_andamento,
        ops_concluidas=concluidas,
        ops_canceladas=canceladas,
        quantidade_planejada_total=planejada_total,
        quantidade_aprovada_total=aprovada_total,
        quantidade_refugada_total=refugada_total,
        quantidade_produzida_total=produzida_total,
        indice_refugo_pct=indice_refugo_pct,
        tempo_produtivo_segundos_total=tempo_produtivo_total,
        tempo_parado_segundos_total=tempo_parado_total,
        paradas_em_andamento=paradas_abertas,
        dispositivos_online=disp_online,
        dispositivos_total=disp_total,
    )


def has_motor_parameters(op: OrdemProducao) -> bool:
    return any(
        val is not None
        for val in (
            op.motor_passos_por_volta,
            op.motor_microsteps,
            op.motor_velocidade,
            op.motor_aceleracao,
            op.motor_sentido,
        )
    )


def format_decimal_or_none(value: Decimal | None) -> float | None:
    return float(value) if value is not None else None
