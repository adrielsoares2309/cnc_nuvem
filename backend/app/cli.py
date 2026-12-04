"""CLI administrativo para provisionamento seguro de usuarios reais no PostgreSQL."""

import argparse
import getpass
import sys

from app.database.session import SessionLocal
from app.schemas.usuario import UserCreate
from app.services.auth_service import create_user, list_users


def cmd_create_user(args: argparse.Namespace) -> int:
    senha = args.senha
    if not senha:
        senha = getpass.getpass("Senha (minimo 6 caracteres): ")
        confirmacao = getpass.getpass("Confirme a senha: ")
        if senha != confirmacao:
            print("Erro: as senhas nao conferem.", file=sys.stderr)
            return 1

    payload = UserCreate(
        nome=args.nome,
        usuario=args.usuario,
        senha=senha,
        perfil=args.perfil.upper(),
        ativo=not args.inativo,
    )
    db = SessionLocal()
    try:
        user = create_user(db, payload)
        print(
            f"Usuario criado com sucesso: id={user.id} usuario={user.usuario} "
            f"perfil={user.perfil} ativo={user.ativo}"
        )
        return 0
    except Exception as exc:
        db.rollback()
        print(f"Erro ao criar usuario: {exc}", file=sys.stderr)
        return 1
    finally:
        db.close()


def cmd_list_users(_args: argparse.Namespace) -> int:
    db = SessionLocal()
    try:
        users = list_users(db)
        if not users:
            print("Nenhum usuario cadastrado na tabela 'usuarios'.")
            return 0
        for u in users:
            print(f"id={u.id} usuario={u.usuario} nome='{u.nome}' perfil={u.perfil} ativo={u.ativo}")
        return 0
    finally:
        db.close()


def main() -> int:
    parser = argparse.ArgumentParser(description="CLI Administrativo — Sistema CNC em Nuvem")
    sub = parser.add_subparsers(dest="command", required=True)

    p_create = sub.add_parser("create-user", help="Cria um usuario real com hash Argon2id")
    p_create.add_argument("--nome", required=True, help="Nome completo de exibicao")
    p_create.add_argument("--usuario", required=True, help="Identificador de login")
    p_create.add_argument(
        "--perfil",
        required=True,
        choices=["OPERADOR", "GESTOR", "ADMIN"],
        help="Perfil de acesso",
    )
    p_create.add_argument("--senha", default=None, help="Senha (se omitida, solicita interativamente)")
    p_create.add_argument("--inativo", action="store_true", help="Cria a conta desativada")
    p_create.set_defaults(func=cmd_create_user)

    p_list = sub.add_parser("list-users", help="Lista usuarios cadastrados")
    p_list.set_defaults(func=cmd_list_users)

    args = parser.parse_args()
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
