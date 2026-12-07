import React, { useCallback, useEffect, useState } from "react";
import { AlertCircle, CheckCircle2, RefreshCw, Send, Settings, Square } from "lucide-react";
import { StatusBadge } from "../../components/StatusBadge";
import { api, ApiError } from "../../services/api";
import type {
  ComandoDispositivo,
  Dispositivo,
  MotorSentido,
  OrdemProducao,
} from "../../types/api";
import { formatDateTime } from "../../utils/format";
import { useManagerRealtime } from "./GerenteLayout";

export function MotorPage(): React.ReactElement {
  const { version } = useManagerRealtime();

  const [ops, setOps] = useState<OrdemProducao[]>([]);
  const [devices, setDevices] = useState<Dispositivo[]>([]);
  const [commands, setCommands] = useState<ComandoDispositivo[]>([]);

  const [selectedOpId, setSelectedOpId] = useState("");
  const [deviceId, setDeviceId] = useState("motor-01");
  const [passos, setPassos] = useState("2048");
  const [microsteps, setMicrosteps] = useState("1");
  const [velocidade, setVelocidade] = useState("");
  const [aceleracao, setAceleracao] = useState("0");
  const [sentido, setSentido] = useState<MotorSentido>("HORARIO");

  const [loading, setLoading] = useState(true);
  const [submitting, setSubmitting] = useState(false);
  const [feedback, setFeedback] = useState<{ type: "success" | "error"; text: string } | null>(null);

  const loadData = useCallback(async () => {
    try {
      const [opsPage, devs, cmds] = await Promise.all([
        api.listOps({ page: 1, page_size: 100 }),
        api.listDevices(),
        api.listMotorCommands({ limit: 40 }),
      ]);
      const eligible = opsPage.items.filter(
        (o) => o.status === "PENDENTE" || o.status === "EM_ANDAMENTO"
      );
      setOps(eligible);
      setDevices(devs);
      setCommands(cmds);

      if (!selectedOpId && eligible.length > 0) {
        const first = eligible[0];
        setSelectedOpId(String(first.id));
        if (first.motor_passos_por_volta) setPassos(String(first.motor_passos_por_volta));
        if (first.motor_microsteps) setMicrosteps(String(first.motor_microsteps));
        if (first.motor_velocidade !== null) setVelocidade(String(first.motor_velocidade));
        if (first.motor_aceleracao !== null) setAceleracao(String(first.motor_aceleracao));
        if (first.motor_sentido) setSentido(first.motor_sentido);
      }
    } catch (err) {
      setFeedback({
        type: "error",
        text: err instanceof ApiError ? err.message : "Erro ao carregar configuracoes do motor.",
      });
    } finally {
      setLoading(false);
    }
  }, [selectedOpId]);

  useEffect(() => {
    loadData();
  }, [loadData, version]);

  const handleSelectOp = (newOpId: string) => {
    setSelectedOpId(newOpId);
    const op = ops.find((o) => String(o.id) === newOpId);
    if (!op) return;
    setPassos(op.motor_passos_por_volta ? String(op.motor_passos_por_volta) : "2048");
    setMicrosteps(op.motor_microsteps ? String(op.motor_microsteps) : "1");
    setVelocidade(op.motor_velocidade !== null ? String(op.motor_velocidade) : "");
    setAceleracao(op.motor_aceleracao !== null ? String(op.motor_aceleracao) : "0");
    setSentido(op.motor_sentido || "HORARIO");
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setFeedback(null);

    if (!selectedOpId) {
      setFeedback({ type: "error", text: "Selecione uma Ordem de Producao elegivel." });
      return;
    }
    const passosNum = Number(passos);
    const microNum = Number(microsteps);
    const velNum = Number(velocidade);
    const acelNum = Number(aceleracao);

    if (!Number.isInteger(passosNum) || passosNum <= 0) {
      setFeedback({ type: "error", text: "Passos por volta deve ser um inteiro positivo." });
      return;
    }
    if (!Number.isInteger(microNum) || microNum <= 0) {
      setFeedback({ type: "error", text: "Microsteps deve ser um inteiro positivo." });
      return;
    }
    if (velocidade.trim() === "" || Number.isNaN(velNum) || velNum < 0) {
      setFeedback({ type: "error", text: "Informe uma velocidade valida (>= 0)." });
      return;
    }
    if (aceleracao.trim() === "" || Number.isNaN(acelNum) || acelNum < 0) {
      setFeedback({ type: "error", text: "Informe uma aceleracao valida (>= 0)." });
      return;
    }

    setSubmitting(true);
    try {
      const state = await api.updateMotorConfig({
        op_id: Number(selectedOpId),
        device_id: deviceId.trim() || "motor-01",
        motor_passos_por_volta: passosNum,
        motor_microsteps: microNum,
        motor_velocidade: velNum,
        motor_aceleracao: acelNum,
        motor_sentido: sentido,
      });
      setFeedback({
        type: "success",
        text: `Configuracao salva e comando ${state.ultimo_comando?.command_id || ""} enfileirado (estado atual: ${state.ultimo_comando?.status || "PENDING"}). Aguardando ACK real do ESP32.`,
      });
      await loadData();
    } catch (err) {
      setFeedback({
        type: "error",
        text: err instanceof ApiError ? err.message : "Erro ao enviar configuracao do motor.",
      });
    } finally {
      setSubmitting(false);
    }
  };

  const handleStopMotor = async () => {
    setFeedback(null);
    setSubmitting(true);
    try {
      const cmd = await api.stopMotor({
        op_id: selectedOpId ? Number(selectedOpId) : null,
        device_id: deviceId.trim() || "motor-01",
        reason: "PARADA_MANUAL",
      });
      setFeedback({
        type: "success",
        text: `Comando STOP (${cmd.command_id.slice(0, 8)}...) enviado para ${cmd.device_id} (estado: ${cmd.status}).`,
      });
      await loadData();
    } catch (err) {
      setFeedback({
        type: "error",
        text: err instanceof ApiError ? err.message : "Erro ao enviar comando de parada.",
      });
    } finally {
      setSubmitting(false);
    }
  };

  const deviceOptions = Array.from(
    new Set(["motor-01", "rfid-01", ...devices.map((d) => d.device_id)])
  );

  return (
    <div>
      <div className="erp-page-header">
        <div>
          <h1 className="erp-page-title">
            <Settings size={18} strokeWidth={1.9} />
            Gerenciamento do Motor de Passo (28BYJ-48 / ULN2003)
          </h1>
          <p className="erp-page-subtitle">
            Persiste os parametros na OP, publica via Outbox MQTT e acompanha a confirmacao real
            (ACK) do ESP32.
          </p>
        </div>

        <button type="button" className="btn btn-secondary btn-sm" onClick={loadData}>
          <RefreshCw size={14} strokeWidth={1.9} />
          Atualizar
        </button>
      </div>

      <div className="alert alert-info">
        <span>
          <strong>Seguranca de hardware:</strong> a confirmacao MQTT (<em>Publicado</em>) indica
          apenas entrega ao broker. O comando somente passa para <strong>Confirmado (Aplicado)</strong>{" "}
          quando o ESP32 valida os parametros e publica o ACK correspondente. Movimentos fisicos
          permanecem bloqueados no firmware ate validacao em bancada.
        </span>
      </div>

      {feedback && (
        <div
          className={`alert ${feedback.type === "success" ? "alert-success" : "alert-error"}`}
          role="status"
        >
          {feedback.type === "success" ? <CheckCircle2 size={16} /> : <AlertCircle size={16} />}
          <span>{feedback.text}</span>
        </div>
      )}

      <section className="panel">
        <div className="panel-header">
          <h2 className="panel-title">Enviar Configuracao de Parametros por OP</h2>
        </div>
        <div className="panel-body">
          {loading ? (
            <div className="empty-state">Carregando ordens elegiveis...</div>
          ) : ops.length === 0 ? (
            <div className="empty-state">
              Nenhuma OP pendente ou em andamento disponivel para configuracao de motor. Cadastre
              uma OP primeiro.
            </div>
          ) : (
            <form onSubmit={handleSubmit} noValidate>
              <div className="form-grid">
                <div className="form-group">
                  <label className="form-label" htmlFor="motor-op">
                    Ordem de Producao <span className="req">*</span>
                  </label>
                  <select
                    id="motor-op"
                    className="form-select"
                    value={selectedOpId}
                    onChange={(e) => handleSelectOp(e.target.value)}
                    disabled={submitting}
                  >
                    {ops.map((op) => (
                      <option key={op.id} value={op.id}>
                        {op.numero_op} — {op.produto} ({op.status})
                      </option>
                    ))}
                  </select>
                </div>

                <div className="form-group">
                  <label className="form-label" htmlFor="motor-device">
                    Dispositivo ESP32 Destino <span className="req">*</span>
                  </label>
                  <select
                    id="motor-device"
                    className="form-select mono"
                    value={deviceId}
                    onChange={(e) => setDeviceId(e.target.value)}
                    disabled={submitting}
                  >
                    {deviceOptions.map((id) => (
                      <option key={id} value={id}>
                        {id}
                      </option>
                    ))}
                  </select>
                </div>

                <div className="form-group">
                  <label className="form-label" htmlFor="cfg-passos">
                    Passos por Volta <span className="req">*</span>
                  </label>
                  <input
                    id="cfg-passos"
                    type="number"
                    min={1}
                    step={1}
                    className="form-input num"
                    value={passos}
                    onChange={(e) => setPassos(e.target.value)}
                    disabled={submitting}
                  />
                </div>

                <div className="form-group">
                  <label className="form-label" htmlFor="cfg-micro">
                    Microsteps <span className="req">*</span>
                  </label>
                  <input
                    id="cfg-micro"
                    type="number"
                    min={1}
                    step={1}
                    className="form-input num"
                    value={microsteps}
                    onChange={(e) => setMicrosteps(e.target.value)}
                    disabled={submitting}
                  />
                </div>

                <div className="form-group">
                  <label className="form-label" htmlFor="cfg-vel">
                    Velocidade <span className="req">*</span>
                  </label>
                  <input
                    id="cfg-vel"
                    type="number"
                    min={0}
                    step="0.01"
                    className="form-input num"
                    placeholder="Informe valor validado"
                    value={velocidade}
                    onChange={(e) => setVelocidade(e.target.value)}
                    disabled={submitting}
                  />
                </div>

                <div className="form-group">
                  <label className="form-label" htmlFor="cfg-acel">
                    Aceleracao <span className="req">*</span>
                  </label>
                  <input
                    id="cfg-acel"
                    type="number"
                    min={0}
                    step="0.01"
                    className="form-input num"
                    value={aceleracao}
                    onChange={(e) => setAceleracao(e.target.value)}
                    disabled={submitting}
                  />
                </div>

                <div className="form-group">
                  <label className="form-label" htmlFor="cfg-sentido">
                    Sentido <span className="req">*</span>
                  </label>
                  <select
                    id="cfg-sentido"
                    className="form-select"
                    value={sentido}
                    onChange={(e) => setSentido(e.target.value as MotorSentido)}
                    disabled={submitting}
                  >
                    <option value="HORARIO">HORARIO</option>
                    <option value="ANTI_HORARIO">ANTI_HORARIO</option>
                  </select>
                </div>
              </div>

              <div className="form-actions">
                <button type="submit" className="btn btn-primary" disabled={submitting}>
                  <Send size={15} strokeWidth={1.9} />
                  {submitting ? "Persistindo e publicando..." : "Salvar e Publicar Configuracao"}
                </button>
                <button
                  type="button"
                  className="btn btn-danger"
                  disabled={submitting}
                  onClick={handleStopMotor}
                >
                  <Square size={14} strokeWidth={2} />
                  Parar Motor
                </button>
              </div>
            </form>
          )}
        </div>
      </section>

      <section className="panel">
        <div className="panel-header">
          <h2 className="panel-title">Historico e Confirmacao de Comandos ({commands.length})</h2>
        </div>
        <div className="panel-body no-pad">
          {commands.length === 0 ? (
            <div className="empty-state">Nenhum comando de configuracao enviado ate o momento.</div>
          ) : (
            <div className="table-wrap">
              <table className="erp-table">
                <thead>
                  <tr>
                    <th>Command ID</th>
                    <th>Tipo</th>
                    <th>OP</th>
                    <th>Dispositivo</th>
                    <th>Versao</th>
                    <th>Estado</th>
                    <th>Retorno / ACK do ESP32</th>
                    <th>Criado / Confirmado</th>
                  </tr>
                </thead>
                <tbody>
                  {commands.map((c) => (
                    <tr key={c.id}>
                      <td className="mono" style={{ fontSize: 11.5 }}>
                        {c.command_id.slice(0, 12)}...
                      </td>
                      <td className="mono" style={{ fontSize: 11.5 }}>
                        {c.command_type}
                      </td>
                      <td className="mono">{c.numero_op || (c.op_id ? `#${c.op_id}` : "—")}</td>
                      <td className="mono">{c.device_id}</td>
                      <td className="num">v{c.config_version}</td>
                      <td>
                        <StatusBadge value={c.status} />
                      </td>
                      <td style={{ maxWidth: 320, fontSize: 12 }}>
                        {c.ack_message || "Aguardando retorno do dispositivo."}
                      </td>
                      <td className="num" style={{ fontSize: 11.5 }}>
                        <div>Env: {formatDateTime(c.criado_em)}</div>
                        <div>ACK: {formatDateTime(c.acked_at)}</div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      </section>
    </div>
  );
}
