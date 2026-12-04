from datetime import datetime, timezone
import logging

from fastapi import status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.errors import AppError
from app.core.security import create_access_token, hash_password, verify_password
from app.models.usuario import Usuario
from app.schemas.auth import LoginRequest, LoginResponse, UserSummary
from app.schemas.usuario import UserCreate, UserUpdate

logger = logging.getLogger(__name__)


def authenticate_user(db: Session, credentials: LoginRequest) -> LoginResponse:
    username = credentials.usuario.strip()
    user = db.scalar(select(Usuario).where(Usuario.usuario == username))
    if user is None or not verify_password(credentials.senha, user.senha_hash):
        logger.warning("Failed login attempt", extra={"user": username})
        raise AppError(
            code="INVALID_CREDENTIALS",
            message="Usuario ou senha invalidos.",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )
    if not user.ativo:
        logger.warning("Inactive user login blocked", extra={"user": username})
        raise AppError(
            code="USER_INACTIVE",
            message="Esta conta esta desativada. Contate o administrador.",
            status_code=status.HTTP_403_FORBIDDEN,
        )

    token, expires_at = create_access_token(
        subject=user.usuario,
        user_id=user.id,
        perfil=user.perfil,
        nome=user.nome,
    )
    logger.info("User authenticated successfully", extra={"user": user.usuario})
    return LoginResponse(
        access_token=token,
        expires_at=expires_at,
        user=UserSummary.model_validate(user),
    )


def list_users(db: Session) -> list[Usuario]:
    return list(db.scalars(select(Usuario).order_by(Usuario.nome.asc(), Usuario.id.asc())))


def create_user(db: Session, data: UserCreate) -> Usuario:
    username = data.usuario.strip()
    existing = db.scalar(select(Usuario).where(Usuario.usuario == username))
    if existing is not None:
        raise AppError(
            code="USERNAME_ALREADY_EXISTS",
            message=f"O usuario '{username}' ja esta cadastrado.",
            status_code=status.HTTP_409_CONFLICT,
        )

    user = Usuario(
        nome=data.nome.strip(),
        usuario=username,
        senha_hash=hash_password(data.senha),
        perfil=data.perfil,
        ativo=data.ativo,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    logger.info("User created: %s (%s)", user.usuario, user.perfil)
    return user


def update_user(db: Session, user_id: int, data: UserUpdate) -> Usuario:
    user = db.scalar(select(Usuario).where(Usuario.id == user_id))
    if user is None:
        raise AppError(
            code="USER_NOT_FOUND",
            message="Usuario nao encontrado.",
            status_code=status.HTTP_404_NOT_FOUND,
        )

    changes = data.model_dump(exclude_unset=True)
    if "nome" in changes and changes["nome"] is not None:
        user.nome = changes["nome"].strip()
    if "perfil" in changes and changes["perfil"] is not None:
        user.perfil = changes["perfil"]
    if "ativo" in changes and changes["ativo"] is not None:
        user.ativo = changes["ativo"]
    if "senha" in changes and changes["senha"] is not None:
        user.senha_hash = hash_password(changes["senha"])

    user.atualizada_em = datetime.now(timezone.utc)
    db.commit()
    db.refresh(user)
    return user
