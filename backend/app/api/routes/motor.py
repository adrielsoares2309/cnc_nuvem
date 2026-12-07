from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.dependencies.auth import get_current_user, require_roles
from app.database.session import get_db
from app.models.usuario import Usuario
from app.schemas.motor import (
    ComandoDispositivoOut,
    MotorConfigStateOut,
    MotorConfigUpdateRequest,
    MotorStopRequest,
)
from app.services.motor_service import (
    _serialize_command,
    get_command_by_id,
    get_motor_config_state,
    list_commands,
    stop_motor_and_enqueue,
    update_motor_config_and_enqueue,
)
from app.workers.background import flush_pending_outbox_once

router = APIRouter(prefix="/motor", tags=["Motor de Passo"])


@router.get("/config", response_model=MotorConfigStateOut)
def get_motor_config(
    op_id: int | None = Query(default=None),
    device_id: str | None = Query(default=None, max_length=80),
    db: Session = Depends(get_db),
    _current_user: Usuario = Depends(get_current_user),
) -> MotorConfigStateOut:
    return get_motor_config_state(db, op_id=op_id, device_id=device_id)


@router.put("/config", response_model=MotorConfigStateOut)
def put_motor_config(
    payload: MotorConfigUpdateRequest,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_roles("GESTOR", "ADMIN")),
) -> MotorConfigStateOut:
    op, cmd = update_motor_config_and_enqueue(db, payload, user_id=current_user.id)
    # Tenta despacho imediato pelo Outbox (se broker offline, worker retenta automaticamente)
    flush_pending_outbox_once(db)
    db.refresh(cmd)
    return get_motor_config_state(db, op_id=op.id, device_id=cmd.device_id)


@router.post("/stop", response_model=ComandoDispositivoOut)
def post_motor_stop(
    payload: MotorStopRequest,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_roles("GESTOR", "ADMIN")),
) -> ComandoDispositivoOut:
    cmd = stop_motor_and_enqueue(db, payload, user_id=current_user.id)
    flush_pending_outbox_once(db)
    db.refresh(cmd)
    return _serialize_command(cmd)


@router.get("/commands", response_model=list[ComandoDispositivoOut])
def get_motor_commands(
    op_id: int | None = Query(default=None),
    device_id: str | None = Query(default=None, max_length=80),
    limit: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
    _current_user: Usuario = Depends(get_current_user),
) -> list[ComandoDispositivoOut]:
    return list_commands(db, op_id=op_id, device_id=device_id, limit=limit)


@router.get("/commands/{command_id}", response_model=ComandoDispositivoOut)
def get_motor_command(
    command_id: str,
    db: Session = Depends(get_db),
    _current_user: Usuario = Depends(get_current_user),
) -> ComandoDispositivoOut:
    return get_command_by_id(db, command_id)
