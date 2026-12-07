from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.api.dependencies.auth import get_current_user, require_roles
from app.database.session import get_db
from app.models.usuario import Usuario
from app.schemas.common import MOTIVOS_PARADA_OFICIAIS
from app.schemas.producao import (
    EventoParadaClose,
    EventoParadaCreate,
    EventoParadaOut,
    ProductionSummaryOut,
    ResultadoProducaoOut,
)
from app.services.op_service import calculate_production_summary
from app.services.producao_service import (
    close_stop_event,
    create_stop_event,
    list_production_results,
    list_stop_events,
)
from app.workers.background import flush_pending_outbox_once

router = APIRouter(prefix="/production", tags=["Producao e Paradas"])


@router.get("/summary", response_model=ProductionSummaryOut)
def get_production_summary(
    db: Session = Depends(get_db),
    _current_user: Usuario = Depends(get_current_user),
) -> ProductionSummaryOut:
    return calculate_production_summary(db)


@router.get("/events", response_model=list[ResultadoProducaoOut])
def get_production_events(
    op_id: int | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    db: Session = Depends(get_db),
    _current_user: Usuario = Depends(get_current_user),
) -> list[ResultadoProducaoOut]:
    return list_production_results(db, op_id=op_id, limit=limit)


@router.get("/stop-reasons")
def get_stop_reasons(_current_user: Usuario = Depends(get_current_user)) -> dict[str, list[str]]:
    return {"motivos": list(MOTIVOS_PARADA_OFICIAIS)}


@router.get("/stops", response_model=list[EventoParadaOut])
def get_stops(
    op_id: int | None = Query(default=None),
    motivo: str | None = Query(default=None, max_length=100),
    only_open: bool = Query(default=False),
    limit: int = Query(default=100, ge=1, le=500),
    db: Session = Depends(get_db),
    _current_user: Usuario = Depends(get_current_user),
) -> list[EventoParadaOut]:
    return list_stop_events(db, op_id=op_id, motivo=motivo, only_open=only_open, limit=limit)


@router.post("/stops", response_model=EventoParadaOut, status_code=status.HTTP_201_CREATED)
def post_stop(
    payload: EventoParadaCreate,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_roles("GESTOR", "ADMIN")),
) -> EventoParadaOut:
    parada = create_stop_event(db, payload, user_id=current_user.id)
    if parada.fim_parada is None:
        flush_pending_outbox_once(db)
    return EventoParadaOut.model_validate(parada)


@router.patch("/stops/{stop_id}/close", response_model=EventoParadaOut)
def patch_close_stop(
    stop_id: int,
    payload: EventoParadaClose,
    db: Session = Depends(get_db),
    _current_user: Usuario = Depends(require_roles("GESTOR", "ADMIN")),
) -> EventoParadaOut:
    parada = close_stop_event(db, stop_id, payload)
    return EventoParadaOut.model_validate(parada)
