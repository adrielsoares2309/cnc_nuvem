"""Initial CNC Cloud relational schema

Revision ID: 0001_initial_schema
Revises:
Create Date: 2026-12-04
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "0001_initial_schema"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute(
        """
        CREATE OR REPLACE FUNCTION fn_set_atualizada_em()
        RETURNS TRIGGER AS $$
        BEGIN
            NEW.atualizada_em = CURRENT_TIMESTAMP;
            RETURN NEW;
        END;
        $$ LANGUAGE plpgsql;
        """
    )
    op.execute(
        """
        CREATE OR REPLACE FUNCTION fn_set_atualizado_em()
        RETURNS TRIGGER AS $$
        BEGIN
            NEW.atualizado_em = CURRENT_TIMESTAMP;
            RETURN NEW;
        END;
        $$ LANGUAGE plpgsql;
        """
    )

    op.create_table(
        "ordens_producao",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=True), primary_key=True),
        sa.Column("numero_op", sa.String(length=50), nullable=False, unique=True),
        sa.Column("produto", sa.String(length=150), nullable=False),
        sa.Column("descricao", sa.Text(), nullable=True),
        sa.Column("quantidade_planejada", sa.Integer(), nullable=False),
        sa.Column("uid_rfid", sa.String(length=32), nullable=True),
        sa.Column("motor_passos_por_volta", sa.Integer(), nullable=True),
        sa.Column("motor_microsteps", sa.Integer(), nullable=True),
        sa.Column("motor_velocidade", sa.Numeric(10, 2), nullable=True),
        sa.Column("motor_aceleracao", sa.Numeric(10, 2), nullable=True),
        sa.Column("motor_sentido", sa.String(length=10), nullable=True),
        sa.Column("status", sa.String(length=20), nullable=False, server_default=sa.text("'PENDENTE'")),
        sa.Column(
            "criada_em",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
        ),
        sa.Column(
            "atualizada_em",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
        ),
        sa.CheckConstraint("quantidade_planejada > 0", name="ck_ordens_qtd_planejada"),
        sa.CheckConstraint(
            "motor_passos_por_volta IS NULL OR motor_passos_por_volta > 0",
            name="ck_ordens_motor_passos",
        ),
        sa.CheckConstraint(
            "motor_microsteps IS NULL OR motor_microsteps > 0",
            name="ck_ordens_motor_microsteps",
        ),
        sa.CheckConstraint(
            "motor_velocidade IS NULL OR motor_velocidade >= 0",
            name="ck_ordens_motor_velocidade",
        ),
        sa.CheckConstraint(
            "motor_aceleracao IS NULL OR motor_aceleracao >= 0",
            name="ck_ordens_motor_aceleracao",
        ),
        sa.CheckConstraint(
            "motor_sentido IS NULL OR motor_sentido IN ('HORARIO', 'ANTI_HORARIO')",
            name="ck_ordens_motor_sentido",
        ),
        sa.CheckConstraint(
            "status IN ('PENDENTE', 'EM_ANDAMENTO', 'CONCLUIDA', 'CANCELADA')",
            name="ck_ordens_status",
        ),
    )
    op.create_index(
        "uq_ordens_uid_rfid",
        "ordens_producao",
        ["uid_rfid"],
        unique=True,
        postgresql_where=sa.text("uid_rfid IS NOT NULL"),
    )
    op.create_index("ix_ordens_status", "ordens_producao", ["status"])

    op.create_table(
        "usuarios",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=True), primary_key=True),
        sa.Column("nome", sa.String(length=150), nullable=False),
        sa.Column("usuario", sa.String(length=80), nullable=False, unique=True),
        sa.Column("senha_hash", sa.String(length=255), nullable=False),
        sa.Column("perfil", sa.String(length=20), nullable=False),
        sa.Column("ativo", sa.Boolean(), nullable=False, server_default=sa.text("TRUE")),
        sa.Column(
            "criada_em",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
        ),
        sa.Column(
            "atualizada_em",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
        ),
        sa.CheckConstraint("perfil IN ('OPERADOR', 'GESTOR', 'ADMIN')", name="ck_usuarios_perfil"),
    )

    op.create_table(
        "resultados_producao",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=True), primary_key=True),
        sa.Column(
            "op_id",
            sa.BigInteger(),
            sa.ForeignKey("ordens_producao.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("inicio_periodo", sa.DateTime(timezone=True), nullable=False),
        sa.Column("fim_periodo", sa.DateTime(timezone=True), nullable=True),
        sa.Column("quantidade_aprovada", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("quantidade_refugada", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column(
            "tempo_produtivo_segundos",
            sa.BigInteger(),
            nullable=False,
            server_default=sa.text("0"),
        ),
        sa.Column(
            "criado_em",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
        ),
        sa.CheckConstraint("quantidade_aprovada >= 0", name="ck_resultados_qtd_aprovada"),
        sa.CheckConstraint("quantidade_refugada >= 0", name="ck_resultados_qtd_refugada"),
        sa.CheckConstraint("tempo_produtivo_segundos >= 0", name="ck_resultados_tempo_produtivo"),
        sa.CheckConstraint(
            "fim_periodo IS NULL OR fim_periodo > inicio_periodo",
            name="ck_resultados_periodo",
        ),
    )
    op.create_index("ix_resultados_op_inicio", "resultados_producao", ["op_id", "inicio_periodo"])

    op.create_table(
        "eventos_parada",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=True), primary_key=True),
        sa.Column(
            "op_id",
            sa.BigInteger(),
            sa.ForeignKey("ordens_producao.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("inicio_parada", sa.DateTime(timezone=True), nullable=False),
        sa.Column("fim_parada", sa.DateTime(timezone=True), nullable=True),
        sa.Column("motivo", sa.String(length=100), nullable=False),
        sa.Column("observacao", sa.Text(), nullable=True),
        sa.Column(
            "criado_em",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
        ),
        sa.CheckConstraint(
            "fim_parada IS NULL OR fim_parada > inicio_parada",
            name="ck_paradas_periodo",
        ),
    )
    op.create_index("ix_paradas_op_inicio", "eventos_parada", ["op_id", "inicio_parada"])

    op.create_table(
        "dispositivos",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=True), primary_key=True),
        sa.Column("device_id", sa.String(length=80), nullable=False, unique=True),
        sa.Column("tipo", sa.String(length=30), nullable=False, server_default=sa.text("'DESCONHECIDO'")),
        sa.Column("status", sa.String(length=20), nullable=False, server_default=sa.text("'UNKNOWN'")),
        sa.Column("status_origem", sa.String(length=40), nullable=True),
        sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_boot_id", sa.String(length=64), nullable=True),
        sa.Column("last_sequence_number", sa.BigInteger(), nullable=True),
        sa.Column("ultimo_payload", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column(
            "criado_em",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
        ),
        sa.Column(
            "atualizado_em",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
        ),
        sa.CheckConstraint(
            "tipo IN ('RFID', 'PRODUCAO', 'MOTOR', 'HIBRIDO', 'DESCONHECIDO')",
            name="ck_dispositivos_tipo",
        ),
        sa.CheckConstraint(
            "status IN ('ONLINE', 'OFFLINE', 'UNKNOWN')",
            name="ck_dispositivos_status",
        ),
    )

    op.create_table(
        "mensagens_processadas",
        sa.Column("message_id", sa.String(length=64), primary_key=True),
        sa.Column("device_id", sa.String(length=80), nullable=False),
        sa.Column("boot_id", sa.String(length=64), nullable=True),
        sa.Column("sequence_number", sa.BigInteger(), nullable=True),
        sa.Column("topic", sa.String(length=255), nullable=False),
        sa.Column("event_type", sa.String(length=64), nullable=True),
        sa.Column(
            "processada_em",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
        ),
    )
    op.create_index(
        "uq_mensagens_device_boot_seq",
        "mensagens_processadas",
        ["device_id", "boot_id", "sequence_number"],
        unique=True,
        postgresql_where=sa.text("boot_id IS NOT NULL AND sequence_number IS NOT NULL"),
    )

    op.create_table(
        "eventos_rfid",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=True), primary_key=True),
        sa.Column("message_id", sa.String(length=64), nullable=True, unique=True),
        sa.Column("device_id", sa.String(length=80), nullable=False),
        sa.Column("uid_rfid", sa.String(length=32), nullable=False),
        sa.Column(
            "op_id",
            sa.BigInteger(),
            sa.ForeignKey("ordens_producao.id", ondelete="RESTRICT"),
            nullable=True,
        ),
        sa.Column("resultado", sa.String(length=32), nullable=False),
        sa.Column("detalhe", sa.Text(), nullable=True),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "received_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
        ),
        sa.CheckConstraint(
            "resultado IN ('OP_IDENTIFICADA', 'TAG_NAO_CADASTRADA', 'OP_INCOMPATIVEL')",
            name="ck_eventos_rfid_resultado",
        ),
    )
    op.create_index("ix_eventos_rfid_received", "eventos_rfid", ["received_at"])
    op.create_index("ix_eventos_rfid_uid", "eventos_rfid", ["uid_rfid"])

    op.create_table(
        "comandos_dispositivo",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=True), primary_key=True),
        sa.Column("command_id", sa.String(length=64), nullable=False, unique=True),
        sa.Column(
            "op_id",
            sa.BigInteger(),
            sa.ForeignKey("ordens_producao.id", ondelete="RESTRICT"),
            nullable=True,
        ),
        sa.Column("device_id", sa.String(length=80), nullable=False),
        sa.Column("config_version", sa.Integer(), nullable=False, server_default=sa.text("1")),
        sa.Column(
            "command_type",
            sa.String(length=40),
            nullable=False,
            server_default=sa.text("'MOTOR_CONFIG'"),
        ),
        sa.Column("topic", sa.String(length=255), nullable=False),
        sa.Column("payload_json", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False, server_default=sa.text("'PENDING'")),
        sa.Column("tentativas", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("ack_message", sa.Text(), nullable=True),
        sa.Column(
            "created_by_user_id",
            sa.BigInteger(),
            sa.ForeignKey("usuarios.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("acked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "criado_em",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
        ),
        sa.Column(
            "atualizado_em",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
        ),
        sa.CheckConstraint(
            "status IN ('PENDING', 'PUBLISHED', 'APPLIED', 'REJECTED', 'TIMEOUT', 'FAILED')",
            name="ck_comandos_status",
        ),
        sa.CheckConstraint("tentativas >= 0", name="ck_comandos_tentativas"),
    )
    op.create_index("ix_comandos_status", "comandos_dispositivo", ["status", "criado_em"])
    op.create_index("ix_comandos_device", "comandos_dispositivo", ["device_id", "criado_em"])

    op.execute(
        """
        CREATE TRIGGER trg_ordens_atualizada_em
            BEFORE UPDATE ON ordens_producao
            FOR EACH ROW EXECUTE FUNCTION fn_set_atualizada_em();
        CREATE TRIGGER trg_usuarios_atualizada_em
            BEFORE UPDATE ON usuarios
            FOR EACH ROW EXECUTE FUNCTION fn_set_atualizada_em();
        CREATE TRIGGER trg_dispositivos_atualizado_em
            BEFORE UPDATE ON dispositivos
            FOR EACH ROW EXECUTE FUNCTION fn_set_atualizado_em();
        CREATE TRIGGER trg_comandos_atualizado_em
            BEFORE UPDATE ON comandos_dispositivo
            FOR EACH ROW EXECUTE FUNCTION fn_set_atualizado_em();
        """
    )


def downgrade() -> None:
    op.execute("DROP TRIGGER IF EXISTS trg_comandos_atualizado_em ON comandos_dispositivo;")
    op.execute("DROP TRIGGER IF EXISTS trg_dispositivos_atualizado_em ON dispositivos;")
    op.execute("DROP TRIGGER IF EXISTS trg_usuarios_atualizada_em ON usuarios;")
    op.execute("DROP TRIGGER IF EXISTS trg_ordens_atualizada_em ON ordens_producao;")

    op.drop_index("ix_comandos_device", table_name="comandos_dispositivo")
    op.drop_index("ix_comandos_status", table_name="comandos_dispositivo")
    op.drop_table("comandos_dispositivo")

    op.drop_index("ix_eventos_rfid_uid", table_name="eventos_rfid")
    op.drop_index("ix_eventos_rfid_received", table_name="eventos_rfid")
    op.drop_table("eventos_rfid")

    op.drop_index("uq_mensagens_device_boot_seq", table_name="mensagens_processadas")
    op.drop_table("mensagens_processadas")

    op.drop_table("dispositivos")

    op.drop_index("ix_paradas_op_inicio", table_name="eventos_parada")
    op.drop_table("eventos_parada")

    op.drop_index("ix_resultados_op_inicio", table_name="resultados_producao")
    op.drop_table("resultados_producao")

    op.drop_table("usuarios")

    op.drop_index("ix_ordens_status", table_name="ordens_producao")
    op.drop_index("uq_ordens_uid_rfid", table_name="ordens_producao")
    op.drop_table("ordens_producao")

    op.execute("DROP FUNCTION IF EXISTS fn_set_atualizado_em();")
    op.execute("DROP FUNCTION IF EXISTS fn_set_atualizada_em();")
