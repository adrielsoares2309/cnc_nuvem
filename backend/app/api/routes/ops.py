from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.api.dependencies.auth import get_current_user, require_roles
from app.database.session import get_db
from app.models.usuario import Usuario
from app.schemas.common import normalize_uid_rfid
from app.schemas.ordem_producao import (
    OrdemProducaoCreate,
    OrdemProducaoOut,
    OrdemProducaoUpdate,
    PaginatedOrdemProducao,
)
from app.schemas.producao import OpMetricsOut, ResultadoProducaoCreate, ResultadoProducaoOut
from app.services.op_service import (
    calculate_op_metrics,
    create_op,
    get_op_by_id,
    list_ops,
    update_op,
)
from app.services.producao_service import create_production_result
from app.workers.background import flush_pending_outbox_once

router = APIRouter(prefix="/ops", tags=["Ordens de Producao"])


@router.get("", response_model=PaginatedOrdemProducao)
def get_ops(
    search: str | None = Query(default=None, max_length=100),
    status_filter: Literal["PENDENTE", "EM_ANDAMENTO", "CONCLUIDA", "CANCELADA"] | None = Query(
        default=None, alias="status"
    ),
    uid_rfid: str | None = Query(default=None, max_length=64),
    date_from: datetime | None = Query(default=None),
    date_to: datetime | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
    _current_user: Usuario = Depends(require_roles("GESTOR", "ADMIN")),
) -> PaginatedOrdemProducao:
    norm_uid = normalize_uid_rfid(uid_rfid) if uid_rfid else None
    items, total = list_ops(
        db=db,
        search=search,
        status_filter=status_filter,
        uid_rfid=norm_uid,
        date_from=date_from,
        date_to=date_to,
        page=page,
        page_size=page_size,
    )
    return PaginatedOrdemProducao(
        items=[OrdemProducaoOut.model_validate(item) for item in items],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.post("", response_model=OrdemProducaoOut, status_code=status.HTTP_201_CREATED)
def post_op(
    payload: OrdemProducaoCreate,
    db: Session = Depends(get_db),
    _current_user: Usuario = Depends(require_roles("GESTOR", "ADMIN")),
) -> OrdemProducaoOut:
    op = create_op(db, payload)
    return OrdemProducaoOut.model_validate(op)


@router.get("/{op_id}", response_model=OrdemProducaoOut)
def get_op(
    op_id: int,
    db: Session = Depends(get_db),
    _current_user: Usuario = Depends(get_current_user),
) -> OrdemProducaoOut:
    op = get_op_by_id(db, op_id)
    return OrdemProducaoOut.model_validate(op)


@router.patch("/{op_id}", response_model=OrdemProducaoOut)
def patch_op(
    op_id: int,
    payload: OrdemProducaoUpdate,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_roles("GESTOR", "ADMIN")),
) -> OrdemProducaoOut:
    op = update_op(db, op_id, payload, user_id=current_user.id)
    if op.status in ("CONCLUIDA", "CANCELADA"):
        flush_pending_outbox_once(db)
    return OrdemProducaoOut.model_validate(op)


@router.get("/{op_id}/metrics", response_model=OpMetricsOut)
def get_op_metrics(
    op_id: int,
    db: Session = Depends(get_db),
    _current_user: Usuario = Depends(get_current_user),
) -> OpMetricsOut:
    op = get_op_by_id(db, op_id)
    return calculate_op_metrics(db, op)


@router.post("/{op_id}/results", response_model=ResultadoProducaoOut, status_code=status.HTTP_201_CREATED)
def post_op_result(
    op_id: int,
    payload: ResultadoProducaoCreate,
    db: Session = Depends(get_db),
    _current_user: Usuario = Depends(require_roles("GESTOR", "ADMIN")),
) -> ResultadoProducaoOut:
    res = create_production_result(db, op_id, payload)
    return ResultadoProducaoOut.model_validate(res)
