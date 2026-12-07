from datetime import datetime, timedelta, timezone
import json
import uuid

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError

from app.core.config import get_settings
from app.core.security import hash_password
from app.database.session import SessionLocal
from app.main import create_app
from app.models import (
    ComandoDispositivo,
    Dispositivo,
    EventoParada,
    EventoRfid,
    MensagemProcessada,
    OrdemProducao,
    ResultadoProducao,
    Usuario,
)
from app.mqtt.handlers import handle_mqtt_message


@pytest.fixture()
def isolated_env(monkeypatch):
    """Fornece TestClient com MQTT externo desabilitado e limpeza garantida dos registros criados."""
    monkeypatch.setenv("MQTT_ENABLED", "false")
    get_settings.cache_clear()

    prefix = f"TEST_{uuid.uuid4().hex[:8].upper()}"
    created_user_ids: list[int] = []
    created_op_ids: list[int] = []
    created_device_ids: list[str] = []
    created_message_ids: list[str] = []

    db = SessionLocal()
    gestor = Usuario(
        nome="Gestor Teste",
        usuario=f"{prefix.lower()}_gestor",
        senha_hash=hash_password("Gestor@123"),
        perfil="GESTOR",
        ativo=True,
    )
    operador = Usuario(
        nome="Operador Teste",
        usuario=f"{prefix.lower()}_operador",
        senha_hash=hash_password("Operador@123"),
        perfil="OPERADOR",
        ativo=True,
    )
    inativo = Usuario(
        nome="Inativo Teste",
        usuario=f"{prefix.lower()}_inativo",
        senha_hash=hash_password("Inativo@123"),
        perfil="OPERADOR",
        ativo=False,
    )
    db.add_all([gestor, operador, inativo])
    db.commit()
    for u in (gestor, operador, inativo):
        db.refresh(u)
        created_user_ids.append(u.id)
    db.close()

    app = create_app()
    with TestClient(app) as client:
        yield {
            "client": client,
            "prefix": prefix,
            "gestor_user": gestor.usuario,
            "operador_user": operador.usuario,
            "inativo_user": inativo.usuario,
            "created_user_ids": created_user_ids,
            "created_op_ids": created_op_ids,
            "created_device_ids": created_device_ids,
            "created_message_ids": created_message_ids,
        }

    # Limpeza rigorosa em ordem reversa de FKs para preservar cnc_cloud limpo
    cleanup_db = SessionLocal()
    try:
        if created_op_ids:
            cleanup_db.execute(
                delete(ComandoDispositivo).where(ComandoDispositivo.op_id.in_(created_op_ids))
            )
            cleanup_db.execute(delete(EventoRfid).where(EventoRfid.op_id.in_(created_op_ids)))
            cleanup_db.execute(delete(EventoParada).where(EventoParada.op_id.in_(created_op_ids)))
            cleanup_db.execute(
                delete(ResultadoProducao).where(ResultadoProducao.op_id.in_(created_op_ids))
            )
            cleanup_db.execute(delete(OrdemProducao).where(OrdemProducao.id.in_(created_op_ids)))

        if created_device_ids:
            cleanup_db.execute(
                delete(EventoRfid).where(EventoRfid.device_id.in_(created_device_ids))
            )
            cleanup_db.execute(
                delete(ComandoDispositivo).where(ComandoDispositivo.device_id.in_(created_device_ids))
            )
            cleanup_db.execute(
                delete(MensagemProcessada).where(MensagemProcessada.device_id.in_(created_device_ids))
            )
            cleanup_db.execute(
                delete(Dispositivo).where(Dispositivo.device_id.in_(created_device_ids))
            )

        if created_message_ids:
            cleanup_db.execute(
                delete(EventoRfid).where(EventoRfid.message_id.in_(created_message_ids))
            )
            cleanup_db.execute(
                delete(MensagemProcessada).where(
                    MensagemProcessada.message_id.in_(created_message_ids)
                )
            )

        if created_user_ids:
            cleanup_db.execute(delete(Usuario).where(Usuario.id.in_(created_user_ids)))
        cleanup_db.commit()
    finally:
        cleanup_db.close()
        get_settings.cache_clear()


def _login(client: TestClient, usuario: str, senha: str) -> str:
    resp = client.post("/api/v1/auth/login", json={"usuario": usuario, "senha": senha})
    assert resp.status_code == 200, resp.text
    return resp.json()["access_token"]


def test_auth_and_rbac_enforcement(isolated_env):
    client = isolated_env["client"]

    # Sem token -> 401
    assert client.get("/api/v1/auth/me").status_code == 401
    assert client.get("/api/v1/ops").status_code == 401

    # Senha errada -> 401
    bad = client.post(
        "/api/v1/auth/login",
        json={"usuario": isolated_env["gestor_user"], "senha": "errada"},
    )
    assert bad.status_code == 401
    assert bad.json()["error"]["code"] == "INVALID_CREDENTIALS"

    # Usuario inativo -> 403
    inactive = client.post(
        "/api/v1/auth/login",
        json={"usuario": isolated_env["inativo_user"], "senha": "Inativo@123"},
    )
    assert inactive.status_code == 403
    assert inactive.json()["error"]["code"] == "USER_INACTIVE"

    # Operador autenticado: acesso permitido a consultas operacionais e bloqueado em rotas administrativas
    op_token = _login(client, isolated_env["operador_user"], "Operador@123")
    op_headers = {"Authorization": f"Bearer {op_token}"}

    me_resp = client.get("/api/v1/auth/me", headers=op_headers)
    assert me_resp.status_code == 200
    assert me_resp.json()["perfil"] == "OPERADOR"

    assert client.get("/api/v1/rfid/current", headers=op_headers).status_code == 200
    assert client.get("/api/v1/devices", headers=op_headers).status_code == 200
    assert client.get("/api/v1/production/summary", headers=op_headers).status_code == 200

    # Bloqueios RBAC do operador
    assert client.get("/api/v1/users", headers=op_headers).status_code == 403
    assert (
        client.post(
            "/api/v1/ops",
            headers=op_headers,
            json={
                "numero_op": f"{isolated_env['prefix']}-FORBIDDEN",
                "produto": "Peca",
                "quantidade_planejada": 10,
            },
        ).status_code
        == 403
    )
    assert (
        client.put(
            "/api/v1/motor/config",
            headers=op_headers,
            json={
                "op_id": 1,
                "motor_passos_por_volta": 2048,
                "motor_microsteps": 1,
                "motor_velocidade": 10,
                "motor_aceleracao": 0,
                "motor_sentido": "HORARIO",
            },
        ).status_code
        == 403
    )
    assert (
        client.post(
            "/api/v1/motor/stop",
            headers=op_headers,
            json={"device_id": "motor-01", "reason": "TESTE"},
        ).status_code
        == 403
    )


def test_op_integrity_results_stops_and_indicators(isolated_env):
    client = isolated_env["client"]
    prefix = isolated_env["prefix"]
    gestor_token = _login(client, isolated_env["gestor_user"], "Gestor@123")
    headers = {"Authorization": f"Bearer {gestor_token}"}

    # 1. Cadastrar OP com UID preservando zero a esquerda e parametros de motor
    uid_raw = f"00 {uuid.uuid4().hex[:6]}"
    uid_expected = uid_raw.replace(" ", "").upper()
    resp = client.post(
        "/api/v1/ops",
        headers=headers,
        json={
            "numero_op": f"{prefix}-OP01",
            "produto": "Eixo CNC 42mm",
            "descricao": "Usinagem de precisao",
            "quantidade_planejada": 100,
            "uid_rfid": uid_raw,
            "motor_passos_por_volta": 2048,
            "motor_microsteps": 1,
            "motor_velocidade": 12.5,
            "motor_aceleracao": 2.0,
            "motor_sentido": "HORARIO",
        },
    )
    assert resp.status_code == 201, resp.text
    op = resp.json()
    isolated_env["created_op_ids"].append(op["id"])
    assert op["uid_rfid"] == uid_expected
    assert op["uid_rfid"].startswith("00")
    assert op["status"] == "PENDENTE"

    # 2. Rejeitar numero_op duplicado (409)
    dup_num = client.post(
        "/api/v1/ops",
        headers=headers,
        json={
            "numero_op": f"{prefix}-OP01",
            "produto": "Outro",
            "quantidade_planejada": 50,
        },
    )
    assert dup_num.status_code == 409
    assert dup_num.json()["error"]["code"] == "OP_NUMBER_ALREADY_EXISTS"

    # 3. Rejeitar uid_rfid duplicado (409)
    dup_uid = client.post(
        "/api/v1/ops",
        headers=headers,
        json={
            "numero_op": f"{prefix}-OP02",
            "produto": "Outro",
            "quantidade_planejada": 50,
            "uid_rfid": uid_expected,
        },
    )
    assert dup_uid.status_code == 409
    assert dup_uid.json()["error"]["code"] == "UID_RFID_ALREADY_ASSOCIATED"

    # 4. Inserir multiplos periodos de resultado e rejeitar periodo invalido
    now = datetime.now(timezone.utc)
    bad_period = client.post(
        f"/api/v1/ops/{op['id']}/results",
        headers=headers,
        json={
            "inicio_periodo": now.isoformat(),
            "fim_periodo": (now - timedelta(minutes=5)).isoformat(),
            "quantidade_aprovada": 10,
            "quantidade_refugada": 1,
            "tempo_produtivo_segundos": 300,
        },
    )
    assert bad_period.status_code == 422

    r1 = client.post(
        f"/api/v1/ops/{op['id']}/results",
        headers=headers,
        json={
            "inicio_periodo": (now - timedelta(minutes=20)).isoformat(),
            "fim_periodo": (now - timedelta(minutes=10)).isoformat(),
            "quantidade_aprovada": 40,
            "quantidade_refugada": 2,
            "tempo_produtivo_segundos": 500,
        },
    )
    assert r1.status_code == 201
    assert r1.json()["quantidade_total"] == 42

    r2 = client.post(
        f"/api/v1/ops/{op['id']}/results",
        headers=headers,
        json={
            "inicio_periodo": (now - timedelta(minutes=10)).isoformat(),
            "fim_periodo": now.isoformat(),
            "quantidade_aprovada": 35,
            "quantidade_refugada": 3,
            "tempo_produtivo_segundos": 300,
        },
    )
    assert r2.status_code == 201

    # 5. Registrar parada em andamento e encerrar
    stop_open = client.post(
        "/api/v1/production/stops",
        headers=headers,
        json={
            "op_id": op["id"],
            "inicio_parada": (now - timedelta(seconds=120)).isoformat(),
            "motivo": "AJUSTE_DE_MAQUINA",
            "observacao": "Troca de ferramenta",
        },
    )
    assert stop_open.status_code == 201
    stop_id = stop_open.json()["id"]
    assert stop_open.json()["fim_parada"] is None

    # Encerrar com fim anterior ao inicio -> 422
    bad_close = client.patch(
        f"/api/v1/production/stops/{stop_id}/close",
        headers=headers,
        json={"fim_parada": (now - timedelta(seconds=300)).isoformat()},
    )
    assert bad_close.status_code == 422

    # Encerrar corretamente (120 segundos)
    closed = client.patch(
        f"/api/v1/production/stops/{stop_id}/close",
        headers=headers,
        json={"fim_parada": now.isoformat()},
    )
    assert closed.status_code == 200
    assert closed.json()["duracao_segundos"] == 120

    # 6. Verificar indicadores consolidados (docs_database.pdf Cap. 6)
    metrics_resp = client.get(f"/api/v1/ops/{op['id']}/metrics", headers=headers)
    assert metrics_resp.status_code == 200
    m = metrics_resp.json()
    assert m["quantidade_aprovada"] == 75
    assert m["quantidade_refugada"] == 5
    assert m["quantidade_total"] == 80
    assert m["atingimento_pct"] == 75.0
    assert m["indice_refugo_pct"] == 6.25
    assert m["tempo_produtivo_segundos"] == 800
    assert m["tempo_parado_segundos"] == 120
    assert m["tempo_ciclo_medio_segundos"] == 10.0
    assert m["paradas_por_motivo"][0]["motivo"] == "AJUSTE_DE_MAQUINA"
    assert m["paradas_por_motivo"][0]["total_segundos"] == 120

    # 7. Confirmar que exclusao direta de OP referenciada e bloqueada (ON DELETE RESTRICT)
    db = SessionLocal()
    try:
        with pytest.raises(IntegrityError):
            db.execute(delete(OrdemProducao).where(OrdemProducao.id == op["id"]))
            db.commit()
        db.rollback()
    finally:
        db.close()

    # 8. Concluir OP deve desvincular o UID RFID e permitir reutilizacao em nova OP
    conclude_resp = client.patch(
        f"/api/v1/ops/{op['id']}",
        headers=headers,
        json={"status": "CONCLUIDA"},
    )
    assert conclude_resp.status_code == 200, conclude_resp.text
    assert conclude_resp.json()["status"] == "CONCLUIDA"
    assert conclude_resp.json()["uid_rfid"] is None

    reused_resp = client.post(
        "/api/v1/ops",
        headers=headers,
        json={
            "numero_op": f"{prefix}-OP03-REUSO",
            "produto": "Peca Reuso Tag",
            "quantidade_planejada": 30,
            "uid_rfid": uid_expected,
        },
    )
    assert reused_resp.status_code == 201, reused_resp.text
    op_reused = reused_resp.json()
    isolated_env["created_op_ids"].append(op_reused["id"])
    assert op_reused["uid_rfid"] == uid_expected


def test_mqtt_rfid_idempotency_metrics_and_motor_ack(isolated_env):
    client = isolated_env["client"]
    prefix = isolated_env["prefix"]
    gestor_token = _login(client, isolated_env["gestor_user"], "Gestor@123")
    headers = {"Authorization": f"Bearer {gestor_token}"}

    dev_rfid = f"rfid-test-{prefix.lower()}"
    dev_motor = f"motor-test-{prefix.lower()}"
    dev_prod = f"prod-test-{prefix.lower()}"
    isolated_env["created_device_ids"].extend([dev_rfid, dev_motor, dev_prod])

    uid_ok = f"04{uuid.uuid4().hex[:6].upper()}"
    uid_unknown = f"99{uuid.uuid4().hex[:6].upper()}"

    # Cria OP ativa + OP cancelada
    op_ok = client.post(
        "/api/v1/ops",
        headers=headers,
        json={
            "numero_op": f"{prefix}-MQTT-OK",
            "produto": "Flange Aluminio",
            "quantidade_planejada": 20,
            "uid_rfid": uid_ok,
            "motor_passos_por_volta": 2048,
            "motor_microsteps": 1,
            "motor_velocidade": 15.0,
            "motor_aceleracao": 0.0,
            "motor_sentido": "HORARIO",
        },
    ).json()
    isolated_env["created_op_ids"].append(op_ok["id"])

    uid_cancelled = f"88{uuid.uuid4().hex[:6].upper()}"
    op_cancel = client.post(
        "/api/v1/ops",
        headers=headers,
        json={
            "numero_op": f"{prefix}-MQTT-CANCEL",
            "produto": "Peca Cancelada",
            "quantidade_planejada": 5,
            "uid_rfid": uid_cancelled,
        },
    ).json()
    isolated_env["created_op_ids"].append(op_cancel["id"])
    client.patch(f"/api/v1/ops/{op_cancel['id']}", headers=headers, json={"status": "CANCELADA"})

    published_acks: list[tuple[str, str]] = []

    def fake_publish(topic: str, payload: str, _qos: int, _retain: bool) -> bool:
        published_acks.append((topic, payload))
        return True

    db = SessionLocal()
    try:
        # A) Leitura RFID valida com message_id e boot_id
        msg_id_1 = str(uuid.uuid4())
        isolated_env["created_message_ids"].append(msg_id_1)
        rfid_payload = json.dumps(
            {
                "schema_version": 1,
                "message_id": msg_id_1,
                "device_id": dev_rfid,
                "boot_id": "BOOT01",
                "sequence_number": 1,
                "event_type": "rfid.read",
                "occurred_at": datetime.now(timezone.utc).isoformat(),
                "payload": {"uid_hex": uid_ok},
            }
        ).encode()

        handle_mqtt_message(
            db, f"producao/dispositivos/{dev_rfid}/eventos", rfid_payload, publish_fn=fake_publish
        )
        # Reenvio duplicado (QoS 1 retry com mesmo message_id) -> nao pode duplicar evento!
        handle_mqtt_message(
            db, f"producao/dispositivos/{dev_rfid}/eventos", rfid_payload, publish_fn=fake_publish
        )

        rfid_events = list(
            db.scalars(select(EventoRfid).where(EventoRfid.op_id == op_ok["id"]))
        )
        assert len(rfid_events) == 1
        assert rfid_events[0].resultado == "OP_IDENTIFICADA"
        assert len(published_acks) == 2  # ACK de aplicacao enviado inclusive na duplicata

        # OP deve ter transitado para EM_ANDAMENTO
        op_refreshed = db.scalar(select(OrdemProducao).where(OrdemProducao.id == op_ok["id"]))
        assert op_refreshed is not None and op_refreshed.status == "EM_ANDAMENTO"

        # B) Tag nao cadastrada
        msg_id_unk = str(uuid.uuid4())
        isolated_env["created_message_ids"].append(msg_id_unk)
        handle_mqtt_message(
            db,
            f"producao/dispositivos/{dev_rfid}/eventos",
            json.dumps(
                {
                    "schema_version": 1,
                    "message_id": msg_id_unk,
                    "device_id": dev_rfid,
                    "boot_id": "BOOT01",
                    "sequence_number": 2,
                    "event_type": "rfid.read",
                    "payload": {"uid_hex": uid_unknown},
                }
            ).encode(),
        )
        unk_ev = db.scalar(select(EventoRfid).where(EventoRfid.message_id == msg_id_unk))
        assert unk_ev is not None
        assert unk_ev.resultado == "TAG_NAO_CADASTRADA"
        assert unk_ev.op_id is None

        # C) Tag de OP cancelada -> OP_INCOMPATIVEL
        msg_id_cancel = str(uuid.uuid4())
        isolated_env["created_message_ids"].append(msg_id_cancel)
        handle_mqtt_message(
            db,
            f"producao/dispositivos/{dev_rfid}/eventos",
            json.dumps(
                {
                    "schema_version": 1,
                    "message_id": msg_id_cancel,
                    "device_id": dev_rfid,
                    "boot_id": "BOOT01",
                    "sequence_number": 3,
                    "event_type": "rfid.read",
                    "payload": {"uid_hex": uid_cancelled},
                }
            ).encode(),
        )
        cancel_ev = db.scalar(select(EventoRfid).where(EventoRfid.message_id == msg_id_cancel))
        assert cancel_ev is not None
        assert cancel_ev.resultado == "OP_INCOMPATIVEL"

        # D) Metrica incremental via MQTT sem dupla contagem
        msg_metric = str(uuid.uuid4())
        isolated_env["created_message_ids"].append(msg_metric)
        metric_bytes = json.dumps(
            {
                "schema_version": 1,
                "message_id": msg_metric,
                "device_id": dev_prod,
                "boot_id": "BOOTPROD",
                "sequence_number": 10,
                "event_type": "production.metric",
                "occurred_at": datetime.now(timezone.utc).isoformat(),
                "payload": {"op_id": op_ok["id"], "metric_type": "good_count_delta", "value": 3},
            }
        ).encode()
        handle_mqtt_message(db, f"producao/dispositivos/{dev_prod}/metricas", metric_bytes)
        handle_mqtt_message(db, f"producao/dispositivos/{dev_prod}/metricas", metric_bytes)
        res_rows = list(
            db.scalars(select(ResultadoProducao).where(ResultadoProducao.op_id == op_ok["id"]))
        )
        assert len(res_rows) == 1
        assert res_rows[0].quantidade_aprovada == 3

        # E) Configuracao do motor via HTTP + ACK via MQTT
        put_resp = client.put(
            "/api/v1/motor/config",
            headers=headers,
            json={
                "op_id": op_ok["id"],
                "device_id": dev_motor,
                "motor_passos_por_volta": 2048,
                "motor_microsteps": 1,
                "motor_velocidade": 25.0,
                "motor_aceleracao": 5.0,
                "motor_sentido": "ANTI_HORARIO",
            },
        )
        assert put_resp.status_code == 200, put_resp.text
        cmd_id = put_resp.json()["ultimo_comando"]["command_id"]
        assert put_resp.json()["ultimo_comando"]["status"] == "PENDING"

        # Simula ACK do ESP32 no topico config/ack
        ack_bytes = json.dumps(
            {
                "schema_version": 1,
                "command_id": cmd_id,
                "device_id": dev_motor,
                "config_version": put_resp.json()["ultimo_comando"]["config_version"],
                "status": "applied",
                "physical_actuation_enabled": False,
                "message": "Parametros validados em memoria.",
            }
        ).encode()
        handle_mqtt_message(db, f"producao/dispositivos/{dev_motor}/config/ack", ack_bytes)

        cmd_check = client.get(f"/api/v1/motor/commands/{cmd_id}", headers=headers)
        assert cmd_check.status_code == 200
        assert cmd_check.json()["status"] == "APPLIED"
        assert "trava de seguranca" in (cmd_check.json()["ack_message"] or "")

        # E2) Parada manual via POST /api/v1/motor/stop + ACK
        stop_resp = client.post(
            "/api/v1/motor/stop",
            headers=headers,
            json={"op_id": op_ok["id"], "device_id": dev_motor, "reason": "PARADA_MANUAL"},
        )
        assert stop_resp.status_code == 200, stop_resp.text
        stop_cmd_id = stop_resp.json()["command_id"]
        assert stop_resp.json()["command_type"] == "MOTOR_STOP"
        assert stop_resp.json()["topic"] == f"producao/dispositivos/{dev_motor}/comandos"
        assert stop_resp.json()["payload_json"]["command"] == "STOP"

        # E3) Abertura de parada em producao e conclusao de OP enfileiram MOTOR_STOP
        open_stop = client.post(
            "/api/v1/production/stops",
            headers=headers,
            json={"op_id": op_ok["id"], "motivo": "AJUSTE_DE_MAQUINA"},
        )
        assert open_stop.status_code == 201
        conclude_ok = client.patch(
            f"/api/v1/ops/{op_ok['id']}",
            headers=headers,
            json={"status": "CONCLUIDA"},
        )
        assert conclude_ok.status_code == 200
        assert conclude_ok.json()["uid_rfid"] is None

        cmds_for_op = client.get(
            f"/api/v1/motor/commands?op_id={op_ok['id']}", headers=headers
        ).json()
        stop_cmds = [c for c in cmds_for_op if c["command_type"] == "MOTOR_STOP"]
        stop_reasons = [c["payload_json"].get("reason") for c in stop_cmds]
        assert "PARADA_MANUAL" in stop_reasons
        assert "PARADA_AJUSTE_DE_MAQUINA" in stop_reasons
        assert "OP_CONCLUIDA" in stop_reasons
        assert all(c["device_id"] == dev_motor for c in stop_cmds)

        # F) LWT offline atualiza status do dispositivo
        handle_mqtt_message(db, f"producao/dispositivos/{dev_rfid}/availability", b"offline")
        dev_resp = client.get(f"/api/v1/devices/{dev_rfid}", headers=headers)
        assert dev_resp.status_code == 200
        assert dev_resp.json()["status"] == "OFFLINE"
        assert dev_resp.json()["status_origem"] == "LWT"
    finally:
        db.close()
