-- ============================================================================
-- Sistema CNC em Nuvem — DDL de Referencia (PostgreSQL 18)
-- Alinhado a docs/docs_database.pdf (Cap. 8, 10 e 15) e Alembic 0001_initial
-- ============================================================================

-- Funcao generica para atualizar coluna atualizada_em / atualizado_em
CREATE OR REPLACE FUNCTION fn_set_atualizada_em()
RETURNS TRIGGER AS $$
BEGIN
    NEW.atualizada_em = CURRENT_TIMESTAMP;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE OR REPLACE FUNCTION fn_set_atualizado_em()
RETURNS TRIGGER AS $$
BEGIN
    NEW.atualizado_em = CURRENT_TIMESTAMP;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

-- ============================================================================
-- 1. TABELAS PRINCIPAIS DO MODELO DE NEGOCIO (docs_database.pdf Cap. 8)
-- ============================================================================

CREATE TABLE IF NOT EXISTS ordens_producao (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    numero_op VARCHAR(50) NOT NULL UNIQUE,
    produto VARCHAR(150) NOT NULL,
    descricao TEXT,
    quantidade_planejada INTEGER NOT NULL
        CHECK (quantidade_planejada > 0),
    uid_rfid VARCHAR(32),
    motor_passos_por_volta INTEGER
        CHECK (motor_passos_por_volta IS NULL OR motor_passos_por_volta > 0),
    motor_microsteps INTEGER
        CHECK (motor_microsteps IS NULL OR motor_microsteps > 0),
    motor_velocidade NUMERIC(10, 2)
        CHECK (motor_velocidade IS NULL OR motor_velocidade >= 0),
    motor_aceleracao NUMERIC(10, 2)
        CHECK (motor_aceleracao IS NULL OR motor_aceleracao >= 0),
    motor_sentido VARCHAR(20),
    status VARCHAR(20) NOT NULL DEFAULT 'PENDENTE'
        CHECK (status IN ('PENDENTE', 'EM_ANDAMENTO', 'CONCLUIDA', 'CANCELADA')),
    criada_em TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    atualizada_em TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CHECK (motor_sentido IS NULL OR motor_sentido IN ('HORARIO', 'ANTI_HORARIO'))
);

CREATE UNIQUE INDEX IF NOT EXISTS uq_ordens_uid_rfid
    ON ordens_producao (uid_rfid)
    WHERE uid_rfid IS NOT NULL;

CREATE INDEX IF NOT EXISTS ix_ordens_status
    ON ordens_producao (status);

CREATE TABLE IF NOT EXISTS usuarios (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    nome VARCHAR(150) NOT NULL,
    usuario VARCHAR(80) NOT NULL UNIQUE,
    senha_hash VARCHAR(255) NOT NULL,
    perfil VARCHAR(20) NOT NULL
        CHECK (perfil IN ('OPERADOR', 'GESTOR', 'ADMIN')),
    ativo BOOLEAN NOT NULL DEFAULT TRUE,
    criada_em TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    atualizada_em TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS resultados_producao (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    op_id BIGINT NOT NULL
        REFERENCES ordens_producao (id) ON DELETE RESTRICT,
    inicio_periodo TIMESTAMPTZ NOT NULL,
    fim_periodo TIMESTAMPTZ,
    quantidade_aprovada INTEGER NOT NULL DEFAULT 0
        CHECK (quantidade_aprovada >= 0),
    quantidade_refugada INTEGER NOT NULL DEFAULT 0
        CHECK (quantidade_refugada >= 0),
    tempo_produtivo_segundos BIGINT NOT NULL DEFAULT 0
        CHECK (tempo_produtivo_segundos >= 0),
    criado_em TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CHECK (fim_periodo IS NULL OR fim_periodo > inicio_periodo)
);

CREATE INDEX IF NOT EXISTS ix_resultados_op_inicio
    ON resultados_producao (op_id, inicio_periodo);

CREATE TABLE IF NOT EXISTS eventos_parada (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    op_id BIGINT NOT NULL
        REFERENCES ordens_producao (id) ON DELETE RESTRICT,
    inicio_parada TIMESTAMPTZ NOT NULL,
    fim_parada TIMESTAMPTZ,
    motivo VARCHAR(100) NOT NULL,
    observacao TEXT,
    criado_em TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CHECK (fim_parada IS NULL OR fim_parada > inicio_parada)
);

CREATE INDEX IF NOT EXISTS ix_paradas_op_inicio
    ON eventos_parada (op_id, inicio_parada);

-- ============================================================================
-- 2. TABELAS TECNICAS DE INTEGRACAO MQTT / DISPOSITIVOS (docs_database Cap. 10/15)
-- ============================================================================

CREATE TABLE IF NOT EXISTS dispositivos (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    device_id VARCHAR(80) NOT NULL UNIQUE,
    tipo VARCHAR(30) NOT NULL DEFAULT 'DESCONHECIDO'
        CHECK (tipo IN ('RFID', 'PRODUCAO', 'MOTOR', 'HIBRIDO', 'DESCONHECIDO')),
    status VARCHAR(20) NOT NULL DEFAULT 'UNKNOWN'
        CHECK (status IN ('ONLINE', 'OFFLINE', 'UNKNOWN')),
    status_origem VARCHAR(40),
    last_seen_at TIMESTAMPTZ,
    last_boot_id VARCHAR(64),
    last_sequence_number BIGINT,
    ultimo_payload JSONB,
    criado_em TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    atualizado_em TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS mensagens_processadas (
    message_id VARCHAR(64) PRIMARY KEY,
    device_id VARCHAR(80) NOT NULL,
    boot_id VARCHAR(64),
    sequence_number BIGINT,
    topic VARCHAR(255) NOT NULL,
    event_type VARCHAR(64),
    processada_em TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE UNIQUE INDEX IF NOT EXISTS uq_mensagens_device_boot_seq
    ON mensagens_processadas (device_id, boot_id, sequence_number)
    WHERE boot_id IS NOT NULL AND sequence_number IS NOT NULL;

CREATE TABLE IF NOT EXISTS eventos_rfid (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    message_id VARCHAR(64) UNIQUE,
    device_id VARCHAR(80) NOT NULL,
    uid_rfid VARCHAR(32) NOT NULL,
    op_id BIGINT
        REFERENCES ordens_producao (id) ON DELETE RESTRICT,
    resultado VARCHAR(32) NOT NULL
        CHECK (resultado IN ('OP_IDENTIFICADA', 'TAG_NAO_CADASTRADA', 'OP_INCOMPATIVEL')),
    detalhe TEXT,
    occurred_at TIMESTAMPTZ,
    received_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS ix_eventos_rfid_received
    ON eventos_rfid (received_at DESC);

CREATE INDEX IF NOT EXISTS ix_eventos_rfid_uid
    ON eventos_rfid (uid_rfid);

CREATE TABLE IF NOT EXISTS comandos_dispositivo (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    command_id VARCHAR(64) NOT NULL UNIQUE,
    op_id BIGINT
        REFERENCES ordens_producao (id) ON DELETE RESTRICT,
    device_id VARCHAR(80) NOT NULL,
    config_version INTEGER NOT NULL DEFAULT 1,
    command_type VARCHAR(40) NOT NULL DEFAULT 'MOTOR_CONFIG',
    topic VARCHAR(255) NOT NULL,
    payload_json JSONB NOT NULL,
    status VARCHAR(20) NOT NULL DEFAULT 'PENDING'
        CHECK (status IN ('PENDING', 'PUBLISHED', 'APPLIED', 'REJECTED', 'TIMEOUT', 'FAILED')),
    tentativas INTEGER NOT NULL DEFAULT 0 CHECK (tentativas >= 0),
    ack_message TEXT,
    created_by_user_id BIGINT
        REFERENCES usuarios (id) ON DELETE SET NULL,
    published_at TIMESTAMPTZ,
    acked_at TIMESTAMPTZ,
    criado_em TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    atualizado_em TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS ix_comandos_status
    ON comandos_dispositivo (status, criado_em);

CREATE INDEX IF NOT EXISTS ix_comandos_device
    ON comandos_dispositivo (device_id, criado_em DESC);

-- Triggers de atualizacao automatica de timestamps
DROP TRIGGER IF EXISTS trg_ordens_atualizada_em ON ordens_producao;
CREATE TRIGGER trg_ordens_atualizada_em
    BEFORE UPDATE ON ordens_producao
    FOR EACH ROW EXECUTE FUNCTION fn_set_atualizada_em();

DROP TRIGGER IF EXISTS trg_usuarios_atualizada_em ON usuarios;
CREATE TRIGGER trg_usuarios_atualizada_em
    BEFORE UPDATE ON usuarios
    FOR EACH ROW EXECUTE FUNCTION fn_set_atualizada_em();

DROP TRIGGER IF EXISTS trg_dispositivos_atualizado_em ON dispositivos;
CREATE TRIGGER trg_dispositivos_atualizado_em
    BEFORE UPDATE ON dispositivos
    FOR EACH ROW EXECUTE FUNCTION fn_set_atualizado_em();

DROP TRIGGER IF EXISTS trg_comandos_atualizado_em ON comandos_dispositivo;
CREATE TRIGGER trg_comandos_atualizado_em
    BEFORE UPDATE ON comandos_dispositivo
    FOR EACH ROW EXECUTE FUNCTION fn_set_atualizado_em();
