import React, { useCallback, useEffect, useState } from "react";
import {
  Activity,
  AlertTriangle,
  CheckCircle2,
  Clock,
  Cpu,
  Play,
  Radio,
  RefreshCw,
  Square,
  WifiOff,
} from "lucide-react";
import { StatusBadge } from "../../components/StatusBadge";
import { api, ApiError } from "../../services/api";
import type {
  CurrentProcess,
  Dispositivo,
  EventoParada,
  OrdemProducao,
  ProductionSummary,
} from "../../types/api";
import {
  formatDateTime,
  formatDuration,
  formatNumber,
  formatPercent,
  formatTextOrDash,
} from "../../utils/format";
import { useManagerRealtime } from "./GerenteLayout";

export function ProcessoPage(): React.ReactElement {
  const { version } = useManagerRealtime();

  const [summary, setSummary] = useState<ProductionSummary | null>(null);
  const [processo, setProcesso] = useState<CurrentProcess | null>(null);
  const [devices, setDevices] = useState<Dispositivo[]>([]);
  const [stops, setStops] = useState<EventoParada[]>([]);
  const [activeOps, setActiveOps] = useState<OrdemProducao[]>([]);
  const [stopReasons, setStopReasons] = useState<string[]>([]);

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [lastSyncedAt, setLastSyncedAt] = useState<string | null>(null);

  // Formulario de abertura de parada
  const [stopOpId, setStopOpId] = useState("");
  const [stopReason, setStopReason] = useState("");
  const [stopObs, setStopObs] = useState("");
  const [stopSaving, setStopSaving] = useState(false);
  const [stopFeedback, setStopFeedback] = useState<{ type: "success" | "error"; text: string } | null>(
    null
  );
  const [motorSubmitting, setMotorSubmitting] = useState(false);
  const [motorFeedback, setMotorFeedback] = useState<{ type: "success" | "error"; text: string } | null>(
    null
  );

  const loadAll = useCallback(async () => {
    try {
      const [sum, cur, devs, stps, opsPage, reasons] = await Promise.all([
        api.getProductionSummary(),
        api.getCurrentProcess(),
        api.listDevices(),
        api.listStops({ limit: 30 }),
        api.listOps({ page: 1, page_size: 50 }),
        api.getStopReasons(),
      ]);
      setSummary(sum);
      setProcesso(cur);
      setDevices(devs);
      setStops(stps);
      const eligible = opsPage.items.filter(
        (o) => o.status === "PENDENTE" || o.status === "EM_ANDAMENTO"
      );
      setActiveOps(eligible);
      setStopReasons(reasons.motivos);
      if (!stopReason && reasons.motivos.length > 0) {
        setStopReason(reasons.motivos[0]);
      }
      if (!stopOpId && cur.ordem && (cur.ordem.status === "PENDENTE" || cur.ordem.status === "EM_ANDAMENTO")) {
        setStopOpId(String(cur.ordem.id));
      } else if (!stopOpId && eligible.length > 0) {
        setStopOpId(String(eligible[0].id));
      }

      setError(null);
      setLastSyncedAt(new Date().toISOString());
    } catch (err) {
      if (err instanceof ApiError) {
        setError(err.message);
      } else {
        setError("Falha de comunicacao ao consultar indicadores e dispositivos.");
      }
    } finally {
      setLoading(false);
    }
  }, [stopOpId, stopReason]);

  useEffect(() => {
    loadAll();
  }, [loadAll, version]);

  const handleOpenStop = async (e: React.FormEvent) => {
    e.preventDefault();
    setStopFeedback(null);
    if (!stopOpId || !stopReason) {
      setStopFeedback({ type: "error", text: "Selecione a OP e o motivo da parada." });
      return;
    }
    setStopSaving(true);
    try {
      await api.createStop({
        op_id: Number(stopOpId),
        motivo: stopReason,
        observacao: stopObs.trim() || null,
      });
      setStopObs("");
      setStopFeedback({ type: "success", text: "Evento de parada registrado com sucesso." });
      await loadAll();
    } catch (err) {
      setStopFeedback({
        type: "error",
        text: err instanceof ApiError ? err.message : "Erro ao registrar parada.",
      });
    } finally {
      setStopSaving(false);
    }
  };

  const handleCloseStop = async (stopId: number) => {
    setStopFeedback(null);
    try {
      await api.closeStop(stopId);
      setStopFeedback({ type: "success", text: `Parada #${stopId} encerrada.` });
      await loadAll();
    } catch (err) {
      setStopFeedback({
        type: "error",
        text: err instanceof ApiError ? err.message : "Erro ao encerrar parada.",
      });
    }
  };

  const handleStopMotor = async () => {
    setMotorFeedback(null);
    setStopFeedback(null);
    setMotorSubmitting(true);
    try {
      const cmd = await api.stopMotor({
        op_id: processo?.ordem?.id ?? null,
        reason: "PARADA_MANUAL",
      });
      setMotorFeedback({
        type: "success",
        text: `Comando STOP (${cmd.command_id.slice(0, 8)}...) enviado para ${cmd.device_id} (${cmd.status}).`,
      });
      await loadAll();
    } catch (err) {
      setMotorFeedback({
        type: "error",
        text: err instanceof ApiError ? err.message : "Erro ao enviar comando de parada do motor.",
      });
    } finally {
      setMotorSubmitting(false);
    }
  };

  const handleStartProcess = async () => {
    setMotorFeedback(null);
    const op = processo?.ordem;
    if (!op) {
      setMotorFeedback({ type: "error", text: "Aproxime uma tag associada a uma OP antes de iniciar." });
      return;
    }

    const speed = Number(op.motor_velocidade);
    if (
      !op.motor_passos_por_volta ||
      !Number.isFinite(speed) ||
      speed <= 0 ||
      op.status === "CONCLUIDA" ||
      op.status === "CANCELADA"
    ) {
      setMotorFeedback({
        type: "error",
        text: "Configure passos por volta e uma velocidade maior que zero para esta OP antes de iniciar.",
      });
      return;
    }

    setMotorSubmitting(true);
    try {
      const state = await api.updateMotorConfig({
        op_id: op.id,
        device_id: "motor-01",
        motor_passos_por_volta: op.motor_passos_por_volta,
        motor_microsteps: op.motor_microsteps ?? 1,
        motor_velocidade: speed,
        motor_aceleracao: Number(op.motor_aceleracao ?? 0),
        motor_sentido: op.motor_sentido ?? "HORARIO",
      });
      const command = state.ultimo_comando;
      setMotorFeedback({
        type: "success",
        text: `Comando de inicio ${command ? `(${command.command_id.slice(0, 8)}...)` : ""} enviado para ${state.device_id} (${command?.status || "PENDING"}). Aguarde a confirmacao do ESP32.`,
      });
      await loadAll();
    } catch (err) {
      setMotorFeedback({
        type: "error",
        text: err instanceof ApiError ? err.message : "Erro ao enviar comando de inicio do motor.",
      });
    } finally {
      setMotorSubmitting(false);
    }
  };

  const opAtual = processo?.ordem;
  const velocidadeAtual = Number(opAtual?.motor_velocidade);
  const podeIniciarProcesso = Boolean(
    opAtual &&
      opAtual.motor_passos_por_volta &&
      Number.isFinite(velocidadeAtual) &&
      velocidadeAtual > 0 &&
      opAtual.status !== "CONCLUIDA" &&
      opAtual.status !== "CANCELADA"
  );

  return (
    <div>
      <div className="erp-page-header">
        <div>
          <h1 className="erp-page-title">
            <Activity size={18} strokeWidth={1.9} />
            Acompanhamento de Producao e Dispositivos
          </h1>
          <p className="erp-page-subtitle">
            Indicadores consolidados a partir dos registros reais do PostgreSQL e eventos MQTT.
          </p>
        </div>

        <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
          {lastSyncedAt && (
            <span style={{ fontSize: 11.5, color: "var(--color-text-secondary)" }}>
              Atualizado em: <strong className="num">{formatDateTime(lastSyncedAt)}</strong>
            </span>
          )}
          <button type="button" className="btn btn-secondary btn-sm" onClick={loadAll}>
            <RefreshCw size={14} strokeWidth={1.9} />
            Atualizar
          </button>
        </div>
      </div>

      {error && (
        <div className="alert alert-error" role="alert">
          <WifiOff size={16} strokeWidth={1.9} style={{ flexShrink: 0, marginTop: 1 }} />
          <div>
            <strong>Erro de comunicacao:</strong> {error}
            {lastSyncedAt && ` (ultima atualizacao valida: ${formatDateTime(lastSyncedAt)})`}
          </div>
        </div>
      )}

      {loading && !summary ? (
        <div className="panel">
          <div className="empty-state">Carregando indicadores operacionais...</div>
        </div>
      ) : (
        <>
          {/* KPIs Reais */}
          {summary && (
            <div className="kpi-strip">
              <div className="kpi-box">
                <div className="kpi-label">Ordens de Producao</div>
                <div className="kpi-value">{formatNumber(summary.total_ops)}</div>
                <div className="kpi-meta">
                  {summary.ops_em_andamento} em andamento | {summary.ops_pendentes} pendentes
                </div>
              </div>
              <div className="kpi-box">
                <div className="kpi-label">Total Produzido</div>
                <div className="kpi-value">{formatNumber(summary.quantidade_produzida_total)}</div>
                <div className="kpi-meta">
                  Planejado: {formatNumber(summary.quantidade_planejada_total)}
                </div>
              </div>
              <div className="kpi-box">
                <div className="kpi-label">Pecas Aprovadas</div>
                <div className="kpi-value" style={{ color: "var(--color-success)" }}>
                  {formatNumber(summary.quantidade_aprovada_total)}
                </div>
                <div className="kpi-meta">Producao conforme</div>
              </div>
              <div className="kpi-box">
                <div className="kpi-label">Refugo</div>
                <div
                  className="kpi-value"
                  style={{
                    color:
                      summary.quantidade_refugada_total > 0
                        ? "var(--color-error)"
                        : "var(--color-text)",
                  }}
                >
                  {formatNumber(summary.quantidade_refugada_total)}
                </div>
                <div className="kpi-meta">Indice: {formatPercent(summary.indice_refugo_pct)}</div>
              </div>
              <div className="kpi-box">
                <div className="kpi-label">Tempo Produtivo</div>
                <div className="kpi-value">
                  {formatDuration(summary.tempo_produtivo_segundos_total)}
                </div>
                <div className="kpi-meta">
                  Tempo parado: {formatDuration(summary.tempo_parado_segundos_total)}
                </div>
              </div>
              <div className="kpi-box">
                <div className="kpi-label">Dispositivos ESP32</div>
                <div className="kpi-value">
                  {summary.dispositivos_online} / {summary.dispositivos_total}
                </div>
                <div className="kpi-meta">
                  Paradas abertas: {summary.paradas_em_andamento}
                </div>
              </div>
            </div>
          )}

          {/* Processo atual identificado por RFID */}
          <section className="panel">
            <div className="panel-header">
              <h2 className="panel-title">
                <Radio size={15} strokeWidth={1.9} />
                Processo Atual Identificado por RFID
              </h2>
              <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                {processo && <StatusBadge value={processo.estado} />}
                <button
                  type="button"
                  className="btn btn-primary btn-sm"
                  onClick={handleStartProcess}
                  disabled={motorSubmitting || !podeIniciarProcesso}
                  title={
                    podeIniciarProcesso
                      ? "Iniciar o processo e enviar os parametros da OP ao motor"
                      : "Identifique uma OP ativa com passos por volta e velocidade configurados"
                  }
                >
                  <Play size={13} strokeWidth={2} />
                  {motorSubmitting ? "Enviando..." : "Iniciar Processo"}
                </button>
                <button
                  type="button"
                  className="btn btn-danger btn-sm"
                  onClick={handleStopMotor}
                  disabled={motorSubmitting}
                >
                  <Square size={13} strokeWidth={2} />
                  Parar Motor
                </button>
              </div>
            </div>
            <div className="panel-body">
              <div className="alert alert-info" style={{ marginBottom: 12 }}>
                <span>
                  Iniciar Processo envia os parametros da OP ao ESP32. O giro fisico depende de
                  MOTOR_PHYSICAL_ENABLED estar habilitado no firmware e do hardware ter sido
                  validado em bancada.
                </span>
              </div>
              {motorFeedback && (
                <div
                  className={`alert ${motorFeedback.type === "success" ? "alert-success" : "alert-error"}`}
                  role="status"
                  style={{ marginBottom: 12 }}
                >
                  <span>{motorFeedback.text}</span>
                </div>
              )}
              {!processo || processo.estado === "AGUARDANDO_LEITURA" ? (
                <div className="empty-state" style={{ padding: "12px 0" }}>
                  Nenhuma leitura RFID recente. O sistema aguarda apresentacao de uma tag ao leitor
                  ESP32.
                </div>
              ) : processo.estado === "TAG_NAO_CADASTRADA" ? (
                <div className="alert alert-warning" style={{ marginBottom: 0 }}>
                  <AlertTriangle size={16} strokeWidth={1.9} />
                  <div>
                    <strong>Tag nao cadastrada:</strong> UID{" "}
                    <span className="mono" style={{ fontWeight: 700 }}>
                      {processo.evento_rfid?.uid_rfid}
                    </span>{" "}
                    lido por <span className="mono">{processo.evento_rfid?.device_id}</span> em{" "}
                    {formatDateTime(processo.evento_rfid?.received_at)}. Associe esta tag no menu{" "}
                    <strong>Cadastro de OP</strong> ou <strong>Historico de OPs</strong>.
                  </div>
                </div>
              ) : (
                <div>
                  {processo.estado === "OP_INCOMPATIVEL" && (
                    <div className="alert alert-error">
                      <AlertTriangle size={16} strokeWidth={1.9} />
                      <span>{processo.evento_rfid?.detalhe}</span>
                    </div>
                  )}
                  {processo.estado === "OP_IDENTIFICADA" && (
                    <div className="alert alert-success">
                      <CheckCircle2 size={16} strokeWidth={1.9} />
                      <span>{processo.evento_rfid?.detalhe}</span>
                    </div>
                  )}
                  {processo.ordem && (
                    <div className="kv-grid">
                      <div className="kv-item">
                        <span className="kv-label">Numero da OP</span>
                        <span className="kv-value mono">{processo.ordem.numero_op}</span>
                      </div>
                      <div className="kv-item">
                        <span className="kv-label">Produto</span>
                        <span className="kv-value">{processo.ordem.produto}</span>
                      </div>
                      <div className="kv-item">
                        <span className="kv-label">UID RFID</span>
                        <span className="kv-value mono">
                          {formatTextOrDash(processo.ordem.uid_rfid)}
                        </span>
                      </div>
                      <div className="kv-item">
                        <span className="kv-label">Estado OP</span>
                        <span className="kv-value">
                          <StatusBadge value={processo.ordem.status} />
                        </span>
                      </div>
                      <div className="kv-item">
                        <span className="kv-label">Dispositivo Leitor</span>
                        <span className="kv-value mono">
                          {formatTextOrDash(processo.evento_rfid?.device_id)}
                        </span>
                      </div>
                      <div className="kv-item">
                        <span className="kv-label">Ultima Leitura</span>
                        <span className="kv-value num">
                          {formatDateTime(processo.evento_rfid?.received_at)}
                        </span>
                      </div>
                      <div className="kv-item">
                        <span className="kv-label">Aprovadas / Planejado</span>
                        <span className="kv-value num">
                          {processo.metricas
                            ? `${formatNumber(processo.metricas.quantidade_aprovada)} / ${formatNumber(processo.metricas.quantidade_planejada)}`
                            : "—"}
                        </span>
                      </div>
                      <div className="kv-item">
                        <span className="kv-label">Ultimo Comando Motor</span>
                        <span className="kv-value">
                          {processo.ultimo_comando_motor ? (
                            <StatusBadge value={processo.ultimo_comando_motor.status} />
                          ) : (
                            "—"
                          )}
                        </span>
                      </div>
                    </div>
                  )}
                </div>
              )}
            </div>
          </section>

          <div className="grid-2">
            {/* Dispositivos ESP32 */}
            <section className="panel">
              <div className="panel-header">
                <h2 className="panel-title">
                  <Cpu size={15} strokeWidth={1.9} />
                  Estado dos Dispositivos ESP32 ({devices.length})
                </h2>
              </div>
              <div className="panel-body no-pad">
                {devices.length === 0 ? (
                  <div className="empty-state">
                    Nenhum dispositivo ESP32 registrado ate o momento.
                  </div>
                ) : (
                  <div className="table-wrap">
                    <table className="erp-table">
                      <thead>
                        <tr>
                          <th>Device ID</th>
                          <th>Tipo</th>
                          <th>Estado</th>
                          <th>Origem</th>
                          <th>Ultima Comunicacao</th>
                        </tr>
                      </thead>
                      <tbody>
                        {devices.map((d) => (
                          <tr key={d.id}>
                            <td className="mono">{d.device_id}</td>
                            <td>{d.tipo}</td>
                            <td>
                              <StatusBadge value={d.status} />
                            </td>
                            <td style={{ fontSize: 11.5 }}>{formatTextOrDash(d.status_origem)}</td>
                            <td className="num">{formatDateTime(d.last_seen_at)}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </div>
            </section>

            {/* Registro e Historico de Paradas */}
            <section className="panel">
              <div className="panel-header">
                <h2 className="panel-title">
                  <Clock size={15} strokeWidth={1.9} />
                  Eventos de Parada ({stops.length})
                </h2>
              </div>
              <div className="panel-body">
                {stopFeedback && (
                  <div
                    className={`alert ${stopFeedback.type === "success" ? "alert-success" : "alert-error"}`}
                  >
                    <span>{stopFeedback.text}</span>
                  </div>
                )}

                <form onSubmit={handleOpenStop} style={{ marginBottom: 12 }}>
                  <div className="form-grid" style={{ gridTemplateColumns: "1fr 1fr" }}>
                    <div className="form-group">
                      <label className="form-label" htmlFor="stop-op">
                        Ordem de Producao
                      </label>
                      <select
                        id="stop-op"
                        className="form-select"
                        value={stopOpId}
                        onChange={(e) => setStopOpId(e.target.value)}
                        disabled={activeOps.length === 0 || stopSaving}
                      >
                        {activeOps.length === 0 ? (
                          <option value="">Nenhuma OP ativa ou pendente</option>
                        ) : (
                          activeOps.map((op) => (
                            <option key={op.id} value={op.id}>
                              {op.numero_op} — {op.produto}
                            </option>
                          ))
                        )}
                      </select>
                    </div>
                    <div className="form-group">
                      <label className="form-label" htmlFor="stop-motivo">
                        Motivo Oficial
                      </label>
                      <select
                        id="stop-motivo"
                        className="form-select"
                        value={stopReason}
                        onChange={(e) => setStopReason(e.target.value)}
                        disabled={stopSaving}
                      >
                        {stopReasons.map((m) => (
                          <option key={m} value={m}>
                            {m}
                          </option>
                        ))}
                      </select>
                    </div>
                  </div>

                  <div
                    style={{
                      display: "flex",
                      gap: 8,
                      marginTop: 8,
                      alignItems: "center",
                    }}
                  >
                    <input
                      type="text"
                      className="form-input"
                      placeholder="Observacao opcional sobre a parada..."
                      value={stopObs}
                      onChange={(e) => setStopObs(e.target.value)}
                      disabled={stopSaving}
                    />
                    <button
                      type="submit"
                      className="btn btn-primary btn-sm"
                      disabled={stopSaving || activeOps.length === 0}
                    >
                      {stopSaving ? "Registrando..." : "Registrar Parada"}
                    </button>
                  </div>
                </form>

                {stops.length === 0 ? (
                  <div className="empty-state" style={{ padding: "12px 0" }}>
                    Nenhum evento de parada registrado.
                  </div>
                ) : (
                  <div className="table-wrap">
                    <table className="erp-table">
                      <thead>
                        <tr>
                          <th>OP ID</th>
                          <th>Motivo</th>
                          <th>Inicio</th>
                          <th>Duracao</th>
                          <th className="text-right">Acao</th>
                        </tr>
                      </thead>
                      <tbody>
                        {stops.slice(0, 10).map((s) => (
                          <tr key={s.id}>
                            <td className="num">#{s.op_id}</td>
                            <td>
                              <strong>{s.motivo}</strong>
                              {s.observacao && (
                                <div
                                  style={{ fontSize: 11, color: "var(--color-text-secondary)" }}
                                >
                                  {s.observacao}
                                </div>
                              )}
                            </td>
                            <td className="num">{formatDateTime(s.inicio_parada)}</td>
                            <td className="num">
                              {s.fim_parada ? (
                                formatDuration(s.duracao_segundos)
                              ) : (
                                <span className="badge badge-warning">Aberta</span>
                              )}
                            </td>
                            <td className="text-right">
                              {!s.fim_parada ? (
                                <button
                                  type="button"
                                  className="btn btn-secondary btn-sm"
                                  onClick={() => handleCloseStop(s.id)}
                                >
                                  Encerrar
                                </button>
                              ) : (
                                "—"
                              )}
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
        </>
      )}
    </div>
  );
}
