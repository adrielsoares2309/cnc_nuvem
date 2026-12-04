from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.api.dependencies.auth import get_current_user, require_roles
from app.api.errors import AppError
from app.database.session import get_db
from app.models.usuario import Usuario
from app.schemas.ordem_producao import OrdemProducaoOut
from app.schemas.rfid import (
    CurrentProcessOut,
    EventoRfidOut,
    RfidAssociationCreate,
    RfidLookupOut,
)
from app.services.op_service import associate_rfid_to_op
from app.services.rfid_service import get_current_process, list_rfid_events, lookup_rfid

router = APIRouter(prefix="/rfid", tags=["RFID"])


@router.get("/current", response_model=CurrentProcessOut)
def get_rfid_current(
    db: Session = Depends(get_db),
    _current_user: Usuario = Depends(get_current_user),
) -> CurrentProcessOut:
    return get_current_process(db)


@router.get("/events", response_model=list[EventoRfidOut])
def get_rfid_events(
    uid_rfid: str | None = Query(default=None, max_length=64),
    device_id: str | None = Query(default=None, max_length=80),
    op_id: int | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
    _current_user: Usuario = Depends(get_current_user),
) -> list[EventoRfidOut]:
    try:
        return list_rfid_events(db, uid_rfid=uid_rfid, device_id=device_id, op_id=op_id, limit=limit)
    except ValueError as exc:
        raise AppError(
            code="INVALID_UID_RFID",
            message=str(exc),
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
        )


@router.post("/associations", response_model=OrdemProducaoOut, status_code=status.HTTP_201_CREATED)
def post_rfid_association(
    payload: RfidAssociationCreate,
    db: Session = Depends(get_db),
    _current_user: Usuario = Depends(require_roles("GESTOR", "ADMIN")),
) -> OrdemProducaoOut:
    op = associate_rfid_to_op(db, payload.op_id, payload.uid_rfid)
    return OrdemProducaoOut.model_validate(op)


@router.get("/{uid}", response_model=RfidLookupOut)
def get_rfid_lookup(
    uid: str,
    db: Session = Depends(get_db),
    _current_user: Usuario = Depends(get_current_user),
) -> RfidLookupOut:
    try:
        return lookup_rfid(db, uid)
    except ValueError as exc:
        raise AppError(
            code="INVALID_UID_RFID",
            message=str(exc),
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
        )
