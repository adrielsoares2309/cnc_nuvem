from typing import Callable

import jwt
from fastapi import Depends, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.errors import AppError
from app.core.security import decode_access_token
from app.database.session import get_db
from app.models.usuario import Usuario

bearer_scheme = HTTPBearer(auto_error=False)


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> Usuario:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise AppError(
            code="NOT_AUTHENTICATED",
            message="Autenticacao obrigatoria. Informe um token Bearer valido.",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )

    try:
        payload = decode_access_token(credentials.credentials)
    except jwt.ExpiredSignatureError:
        raise AppError(
            code="TOKEN_EXPIRED",
            message="Sessao expirada. Faca login novamente.",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )
    except jwt.InvalidTokenError:
        raise AppError(
            code="INVALID_TOKEN",
            message="Token de autenticacao invalido.",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )

    user_id = payload.get("uid")
    if not isinstance(user_id, int):
        raise AppError(
            code="INVALID_TOKEN",
            message="Token de autenticacao malformado.",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )

    user = db.scalar(select(Usuario).where(Usuario.id == user_id))
    if user is None:
        raise AppError(
            code="USER_NOT_FOUND",
            message="Usuario nao encontrado.",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )
    if not user.ativo:
        raise AppError(
            code="USER_INACTIVE",
            message="Conta desativada. Contate o administrador.",
            status_code=status.HTTP_403_FORBIDDEN,
        )
    return user


def require_roles(*allowed_roles: str) -> Callable[[Usuario], Usuario]:
    def _checker(current_user: Usuario = Depends(get_current_user)) -> Usuario:
        if current_user.perfil not in allowed_roles:
            raise AppError(
                code="FORBIDDEN",
                message="Seu perfil nao possui permissao para executar esta operacao.",
                status_code=status.HTTP_403_FORBIDDEN,
            )
        return current_user

    return _checker
