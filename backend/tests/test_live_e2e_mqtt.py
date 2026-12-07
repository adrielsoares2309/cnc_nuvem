"""
Teste ponta a ponta REAL (software + broker Mosquitto real + PostgreSQL real + API HTTP + SSE).
Nao simula movimento fisico do motor: valida comunicacao MQTT, persistencia, SSE e protocolo ACK.
"""

import json
import os
import threading
import time
import uuid

import httpx
import paho.mqtt.client as mqtt
import pytest
from sqlalchemy import delete

from app.core.security import hash_password
from app.database.session import SessionLocal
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

LIVE_API_URL = os.getenv("LIVE_API_URL", "http://127.0.0.1:8001")
LIVE_MQTT_HOST = os.getenv("LIVE_MQTT_HOST", "127.0.0.1")
LIVE_MQTT_PORT = int(os.getenv("LIVE_MQTT_PORT", "1883"))


def _server_is_up() -> bool:
    try:
        r = httpx.get(f"{LIVE_API_URL}/health", timeout=2.0)
        return r.status_code == 200 and r.json().get("mqtt") == "connected"
    except Exception:
        return False


@pytest.mark.skipif(not _server_is_up(), reason="Live API/MQTT server not active on LIVE_API_URL")
def test_full_end_to_end_live_mqtt_postgres_sse_flow():
    prefix = f"E2E_{uuid.uuid4().hex[:8].upper()}"
    dev_rfid = f"rfid-e2e-{prefix.lower()}"
    dev_motor = "motor-01"
    uid_hex = f"00{uuid.uuid4().hex[:6].upper()}"
    msg_id = str(uuid.uuid4())

    created_user_ids: list[int] = []
    created_op_ids: list[int] = []
    created_cmd_ids: list[str] = []

    db = SessionLocal()
    motor_existed_before = (
        db.query(Dispositivo).filter(Dispositivo.device_id == dev_motor).first() is not None
    )
    gestor = Usuario(
        nome="Gestor E2E",
        usuario=f"{prefix.lower()}_gestor",
        senha_hash=hash_password("GestorE2E#1"),
        perfil="GESTOR",
        ativo=True,
    )
    operador = Usuario(
        nome="Operador E2E",
        usuario=f"{prefix.lower()}_operador",
        senha_hash=hash_password("OperadorE2E#1"),
        perfil="OPERADOR",
        ativo=True,
    )
    db.add_all([gestor, operador])
    db.commit()
    db.refresh(gestor)
    db.refresh(operador)
    created_user_ids.extend([gestor.id, operador.id])
    db.close()

    sse_events: list[dict] = []
    sse_stop = threading.Event()
    motor_received: list[dict] = []
    motor_event = threading.Event()
    stop_received: list[dict] = []
    stop_event = threading.Event()

    # Cliente MQTT simulando recebimento de configuracao e comando STOP com resposta ACK
    sim_client = mqtt.Client(
        callback_api_version=mqtt.CallbackAPIVersion.VERSION2,
        client_id=f"e2e-sim-{prefix.lower()}",
    )

    def on_sim_connect(client, _userdata, _flags, _rc, _props):
        client.subscribe(f"producao/dispositivos/{dev_motor}/config/set", qos=1)
        client.subscribe(f"producao/dispositivos/{dev_motor}/comandos", qos=1)

    def on_sim_message(client, _userdata, msg):
        try:
            payload = json.loads(msg.payload.decode("utf-8"))
        except Exception:
            return
        if payload.get("numero_op") == f"{prefix}-OP":
            cmd_id = payload["command_id"]
            created_cmd_ids.append(cmd_id)
            is_stop = payload.get("command") == "STOP"
            if is_stop:
                stop_received.append(payload)
            else:
                motor_received.append(payload)
            ack_payload = {
                "schema_version": 1,
                "command_id": cmd_id,
                "device_id": dev_motor,
                "config_version": payload["config_version"],
                "status": "applied",
                "physical_actuation_enabled": False,
                "message": (
                    "Teste E2E comando STOP aplicado."
                    if is_stop
                    else "Teste E2E protocolo ACK validado (sem acionamento fisico)."
                ),
            }
            client.publish(
                f"producao/dispositivos/{dev_motor}/config/ack",
                json.dumps(ack_payload),
                qos=1,
            )
            if is_stop:
                stop_event.set()
            else:
                motor_event.set()

    sim_client.on_connect = on_sim_connect
    sim_client.on_message = on_sim_message
    sim_client.connect(LIVE_MQTT_HOST, LIVE_MQTT_PORT, 30)
    sim_client.loop_start()

    try:
        with httpx.Client(base_url=LIVE_API_URL, timeout=10.0) as http:
            # 1. Login gestor e operador
            g_token = http.post(
                "/api/v1/auth/login",
                json={"usuario": gestor.usuario, "senha": "GestorE2E#1"},
            ).json()["access_token"]
            o_token = http.post(
                "/api/v1/auth/login",
                json={"usuario": operador.usuario, "senha": "OperadorE2E#1"},
            ).json()["access_token"]

            g_headers = {"Authorization": f"Bearer {g_token}"}
            o_headers = {"Authorization": f"Bearer {o_token}"}

            # 2. Abre canal SSE como operador em thread paralela
            def sse_reader():
                with httpx.Client(timeout=None) as stream_http:
                    with stream_http.stream(
                        "GET",
                        f"{LIVE_API_URL}/api/v1/events/stream",
                        headers=o_headers,
                    ) as resp:
                        for line in resp.iter_lines():
                            if sse_stop.is_set():
                                break
                            if line.startswith("data:"):
                                try:
                                    sse_events.append(json.loads(line[5:].strip()))
                                except Exception:
                                    pass

            sse_thread = threading.Thread(target=sse_reader, daemon=True)
            sse_thread.start()
            time.sleep(0.5)

            # 3. Cadastra OP com UID RFID e parametros do motor via API
            op_resp = http.post(
                "/api/v1/ops",
                headers=g_headers,
                json={
                    "numero_op": f"{prefix}-OP",
                    "produto": "Suporte Usinado E2E",
                    "quantidade_planejada": 25,
                    "uid_rfid": uid_hex,
                    "motor_passos_por_volta": 2048,
                    "motor_microsteps": 1,
                    "motor_velocidade": 10.0,
                    "motor_aceleracao": 1.0,
                    "motor_sentido": "HORARIO",
                },
            )
            assert op_resp.status_code == 201, op_resp.text
            op = op_resp.json()
            created_op_ids.append(op["id"])

            # 4. Publica evento RFID real no Mosquitto
            rfid_msg = {
                "schema_version": 1,
                "message_id": msg_id,
                "device_id": dev_rfid,
                "boot_id": "E2EBOOT1",
                "sequence_number": 1,
                "event_type": "rfid.read",
                "payload": {"uid_hex": uid_hex},
            }
            pub_info = sim_client.publish(
                f"producao/dispositivos/{dev_rfid}/eventos",
                json.dumps(rfid_msg),
                qos=1,
            )
            pub_info.wait_for_publish(timeout=5.0)

            # 5. Aguarda Outbox publicar no motor-01 e o ACK retornar ao backend
            assert motor_event.wait(timeout=8.0), "Comando de motor nao recebido via MQTT"
            time.sleep(0.8)

            # 6. Verifica visao do operador pela API
            cur_resp = http.get("/api/v1/rfid/current", headers=o_headers)
            assert cur_resp.status_code == 200
            cur = cur_resp.json()
            assert cur["estado"] == "OP_IDENTIFICADA"
            assert cur["ordem"]["numero_op"] == f"{prefix}-OP"
            assert cur["ordem"]["status"] == "EM_ANDAMENTO"
            assert cur["ultimo_comando_motor"] is not None
            assert cur["ultimo_comando_motor"]["status"] == "APPLIED"

            # 7. Verifica que SSE entregou eventos em tempo real sem recarregar
            sse_event_names = [e.get("event") for e in sse_events]
            assert "rfid.read" in sse_event_names, f"SSE events recebidos: {sse_event_names}"
            assert "motor.command" in sse_event_names, f"SSE events recebidos: {sse_event_names}"

            # 8. Concluir OP deve desvincular RFID e disparar STOP automatico via MQTT
            conclude_resp = http.patch(
                f"/api/v1/ops/{op['id']}",
                headers=g_headers,
                json={"status": "CONCLUIDA"},
            )
            assert conclude_resp.status_code == 200
            assert conclude_resp.json()["uid_rfid"] is None
            assert stop_event.wait(timeout=8.0), "Comando STOP automatico nao recebido via MQTT"
            assert len(stop_received) == 1
            assert stop_received[0]["command"] == "STOP"
            time.sleep(0.5)
            cmds = http.get(f"/api/v1/motor/commands?op_id={op['id']}", headers=g_headers).json()
            stop_cmds = [c for c in cmds if c["command_type"] == "MOTOR_STOP"]
            assert len(stop_cmds) == 1
            assert stop_cmds[0]["status"] == "APPLIED"
    finally:
        sse_stop.set()
        sim_client.disconnect()
        sim_client.loop_stop()

        cleanup_db = SessionLocal()
        try:
            if created_op_ids:
                cleanup_db.execute(
                    delete(ComandoDispositivo).where(ComandoDispositivo.op_id.in_(created_op_ids))
                )
                cleanup_db.execute(
                    delete(EventoRfid).where(EventoRfid.op_id.in_(created_op_ids))
                )
                cleanup_db.execute(
                    delete(EventoParada).where(EventoParada.op_id.in_(created_op_ids))
                )
                cleanup_db.execute(
                    delete(ResultadoProducao).where(ResultadoProducao.op_id.in_(created_op_ids))
                )
                cleanup_db.execute(
                    delete(OrdemProducao).where(OrdemProducao.id.in_(created_op_ids))
                )
            cleanup_db.execute(
                delete(MensagemProcessada).where(MensagemProcessada.message_id == msg_id)
            )
            cleanup_db.execute(delete(Dispositivo).where(Dispositivo.device_id == dev_rfid))
            if created_cmd_ids:
                cleanup_db.execute(
                    delete(ComandoDispositivo).where(
                        ComandoDispositivo.command_id.in_(created_cmd_ids)
                    )
                )
            # Remove dispositivo motor-01 somente se nao existia antes do teste
            if not motor_existed_before:
                cleanup_db.execute(
                    delete(Dispositivo).where(
                        Dispositivo.device_id == dev_motor,
                        Dispositivo.status_origem == "MOTOR_ACK",
                    )
                )
            if created_user_ids:
                cleanup_db.execute(delete(Usuario).where(Usuario.id.in_(created_user_ids)))
            cleanup_db.commit()
        finally:
            cleanup_db.close()
