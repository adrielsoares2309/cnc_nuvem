from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.api.dependencies.auth import get_current_user
from app.api.errors import AppError
from app.database.session import get_db
from app.models.usuario import Usuario
from app.schemas.motor import DispositivoOut
from app.services.device_service import get_device_by_id, list_devices

router = APIRouter(prefix="/devices", tags=["Dispositivos ESP32"])


@router.get("", response_model=list[DispositivoOut])
def get_devices(
    db: Session = Depends(get_db),
    _current_user: Usuario = Depends(get_current_user),
) -> list[DispositivoOut]:
    return [DispositivoOut.model_validate(d) for d in list_devices(db)]


@router.get("/{device_id}", response_model=DispositivoOut)
def get_device(
    device_id: str,
    db: Session = Depends(get_db),
    _current_user: Usuario = Depends(get_current_user),
) -> DispositivoOut:
    device = get_device_by_id(db, device_id)
    if device is None:
        raise AppError(
            code="DEVICE_NOT_FOUND",
            message=f"Dispositivo '{device_id}' nao encontrado.",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    return DispositivoOut.model_validate(device)
