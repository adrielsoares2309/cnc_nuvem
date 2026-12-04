from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.dependencies.auth import get_current_user
from app.database.session import get_db
from app.models.usuario import Usuario
from app.schemas.auth import LoginRequest, LoginResponse, LogoutResponse, UserSummary
from app.services.auth_service import authenticate_user

router = APIRouter(prefix="/auth", tags=["Autenticacao"])


@router.post("/login", response_model=LoginResponse)
def login(payload: LoginRequest, db: Session = Depends(get_db)) -> LoginResponse:
    return authenticate_user(db, payload)


@router.get("/me", response_model=UserSummary)
def me(current_user: Usuario = Depends(get_current_user)) -> UserSummary:
    return UserSummary.model_validate(current_user)


@router.post("/logout", response_model=LogoutResponse)
def logout(current_user: Usuario = Depends(get_current_user)) -> LogoutResponse:
    return LogoutResponse(message=f"Sessao encerrada para '{current_user.usuario}'.")
