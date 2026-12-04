from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.api.dependencies.auth import require_roles
from app.database.session import get_db
from app.models.usuario import Usuario
from app.schemas.auth import UserSummary
from app.schemas.usuario import UserCreate, UserUpdate
from app.services.auth_service import create_user, list_users, update_user

router = APIRouter(prefix="/users", tags=["Usuarios"])


@router.get("", response_model=list[UserSummary])
def get_users(
    db: Session = Depends(get_db),
    _current_user: Usuario = Depends(require_roles("GESTOR", "ADMIN")),
) -> list[UserSummary]:
    return [UserSummary.model_validate(u) for u in list_users(db)]


@router.post("", response_model=UserSummary, status_code=status.HTTP_201_CREATED)
def post_user(
    payload: UserCreate,
    db: Session = Depends(get_db),
    _current_user: Usuario = Depends(require_roles("GESTOR", "ADMIN")),
) -> UserSummary:
    user = create_user(db, payload)
    return UserSummary.model_validate(user)


@router.patch("/{user_id}", response_model=UserSummary)
def patch_user(
    user_id: int,
    payload: UserUpdate,
    db: Session = Depends(get_db),
    _current_user: Usuario = Depends(require_roles("GESTOR", "ADMIN")),
) -> UserSummary:
    user = update_user(db, user_id, payload)
    return UserSummary.model_validate(user)
