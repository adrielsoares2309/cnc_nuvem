import React, { useCallback, useEffect, useState } from "react";
import {
  Activity,
  AlertTriangle,
  CheckCircle2,
  ClipboardList,
  Clock,
  Cpu,
  Radio,
  RefreshCw,
  Settings,
  WifiOff,
} from "lucide-react";
import { AppTopbar } from "../../components/AppTopbar";
import { StatusBadge } from "../../components/StatusBadge";
import { useRealtimeEvents } from "../../hooks/useRealtimeEvents";
import { api, ApiError } from "../../services/api";
import type {
  CurrentProcess,
  Dispositivo,
  EventoParada,
  EventoRfid,
  ResultadoProducao,
} from "../../types/api";
import {
  formatDateTime,
  formatDuration,
  formatNumber,
  formatPercent,
  formatTextOrDash,
} from "../../utils/format";

export function OperadorPage(): React.ReactElement {
  const [processo, setProcesso] = useState<CurrentProcess | null>(null);
  const [devices, setDevices] = useState<Dispositivo[]>([]);
  const [results, setResults] = useState<ResultadoProducao[]>([]);
  const [stops, setStops] = useState<EventoParada[]>([]);
  const [rfidHistory, setRfidHistory] = useState<EventoRfid[]>([]);

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [lastSyncedAt, setLastSyncedAt] = useState<string | null>(null);

  const loadData = useCallback(async () => {
    try {
      const [cur, devs, rfidEvs] = await Promise.all([
        api.getCurrentProcess(),
        api.listDevices(),
        api.listRfidEvents({ limit: 15 }),
      ]);
      setProcesso(cur);
      setDevices(devs);
      setRfidHistory(rfidEvs);

      if (cur.ordem) {
        const [opResults, opStops] = await Promise.all([
          api.listProductionEvents(cur.ordem.id, 20),
          api.listStops({ op_id: cur.ordem.id, limit: 20 }),
        ]);
        setResults(opResults);
        setStops(opStops);
      } else {
        setResults([]);
        setStops([]);
      }

      setError(null);
      setLastSyncedAt(new Date().toISOString());
    } catch (err) {
      if (err instanceof ApiError) {
        setError(err.message);
      } else {
        setError("Falha de comunicacao ao consultar o processo atual.");
      }
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const { status: sseStatus } = useRealtimeEvents(
    useCallback(
      (envelope) => {
        if (
          envelope.event === "rfid.read" ||
          envelope.event === "op.updated" ||
          envelope.event === "production.updated" ||
          envelope.event === "stop.updated" ||
          envelope.event === "device.status" ||
          envelope.event === "motor.command"
        ) {
          loadData();
        }
      },
      [loadData]
    )
  );

  const rfidDevice = devices.find((d) => d.tipo === "RFID" || d.device_id.includes("rfid"));
  const op = processo?.ordem || null;
  const metricas = processo?.metricas || null;
  const ultimoEvento = processo?.evento_rfid || null;
  const ultimoComando = processo?.ultimo_comando_motor || null;

  return (
    <div className="erp-shell">
      <AppTopbar areaLabel="Terminal do Operador" sseStatus={sseStatus} />

      <main className="erp-main" style={{ maxWidth: 1360, width: "100%", margin: "0 auto" }}>
        <div className="erp-page-header">
          <div>
            <h1 className="erp-page-title">
              <Radio size={18} strokeWidth={1.9} />
              Acompanhamento de Ordem de Producao por RFID
            </h1>
            <p className="erp-page-subtitle">
              Visualizacao operacional em tempo real — somente leitura para perfil Operador.
            </p>
          </div>

          <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
            {lastSyncedAt && (
              <span style={{ fontSize: 11.5, color: "var(--color-text-secondary)" }}>
                Ultima atualizacao: <strong className="num">{formatDateTime(lastSyncedAt)}</strong>
              </span>
            )}
            <button type="button" className="btn btn-secondary btn-sm" onClick={loadData}>
              <RefreshCw size={14} strokeWidth={1.9} />
              Atualizar
            </button>
          </div>
        </div>

        {/* Estado de comunicacao / erro */}
        {error && (
          <div className="alert alert-error" role="alert">
            <WifiOff size={16} strokeWidth={1.9} style={{ flexShrink: 0, marginTop: 1 }} />
            <div>
              <strong>Sem comunicacao com o servidor:</strong> {error}
              {lastSyncedAt && (
                <div>
                  Os dados exibidos abaixo podem estar desatualizados (ultima sincronizacao em{" "}
                  {formatDateTime(lastSyncedAt)}).
                </div>
              )}
            </div>
          </div>
        )}

        {/* Alerta de dispositivo RFID offline */}
        {rfidDevice && rfidDevice.status === "OFFLINE" && (
          <div className="alert alert-warning">
            <AlertTriangle size={16} strokeWidth={1.9} style={{ flexShrink: 0, marginTop: 1 }} />
            <div>
              <strong>Leitor RFID offline ({rfidDevice.device_id}):</strong> ultima comunicacao em{" "}
              {formatDateTime(rfidDevice.last_seen_at)} ({rfidDevice.status_origem || "sem origem"}).
            </div>
          </div>
        )}

        {loading && !processo ? (
          <div className="panel">
            <div className="empty-state">Carregando informacoes do processo em andamento...</div>
          </div>
        ) : (
          <>
            {/* Banner de estado RFID (docs_front.pdf secao 8.2) */}
            {processo?.estado === "AGUARDANDO_LEITURA" && (
              <div className="alert alert-info">
                <Radio size={17} strokeWidth={1.9} style={{ flexShrink: 0, marginTop: 1 }} />
                <div>
                  <strong>Aguardando leitura RFID:</strong> nenhuma tag valida foi apresentada ao
                  leitor ESP32. Aproxime uma tag associada a uma OP para iniciar o acompanhamento.
                </div>
              </div>
            )}

            {processo?.estado === "TAG_NAO_CADASTRADA" && ultimoEvento && (
              <div className="alert alert-warning">
                <AlertTriangle size={17} strokeWidth={1.9} style={{ flexShrink: 0, marginTop: 1 }} />
                <div>
                  <strong>Tag nao cadastrada:</strong> o UID{" "}
                  <span className="mono" style={{ fontWeight: 700 }}>
                    {ultimoEvento.uid_rfid}
                  </span>{" "}
                  lido pelo dispositivo <span className="mono">{ultimoEvento.device_id}</span> em{" "}
                  {formatDateTime(ultimoEvento.received_at)} nao possui associacao com nenhuma Ordem
                  de Producao. Solicite ao gerente de processos o cadastro/associacao da tag.
                </div>
              </div>
            )}

            {processo?.estado === "OP_INCOMPATIVEL" && ultimoEvento && op && (
              <div className="alert alert-error">
                <AlertTriangle size={17} strokeWidth={1.9} style={{ flexShrink: 0, marginTop: 1 }} />
                <div>
                  <strong>OP em estado incompativel para execucao:</strong> a tag{" "}
                  <span className="mono">{ultimoEvento.uid_rfid}</span> aponta para a OP{" "}
                  <strong>{op.numero_op}</strong>, que esta no estado{" "}
                  <StatusBadge value={op.status} />. Nenhuma execucao foi iniciada.
                </div>
              </div>
            )}

            {processo?.estado === "OP_IDENTIFICADA" && ultimoEvento && op && (
              <div className="alert alert-success">
                <CheckCircle2 size={17} strokeWidth={1.9} style={{ flexShrink: 0, marginTop: 1 }} />
                <div>
                  <strong>OP identificada via RFID:</strong>{" "}
                  <span className="mono" style={{ fontWeight: 700 }}>
                    {op.numero_op}
                  </span>{" "}
                  — {op.produto} | Tag <span className="mono">{ultimoEvento.uid_rfid}</span> lida por{" "}
                  <span className="mono">{ultimoEvento.device_id}</span> em{" "}
                  {formatDateTime(ultimoEvento.received_at)}.
                </div>
              </div>
            )}

            {/* Dados da OP identificada (somente quando existe OP valida retornada pela API) */}
            {op && metricas && (
              <>
                <div className="kpi-strip">
                  <div className="kpi-box">
                    <div className="kpi-label">Quantidade Planejada</div>
                    <div className="kpi-value">{formatNumber(metricas.quantidade_planejada)}</div>
                    <div className="kpi-meta">Meta cadastrada na OP</div>
                  </div>
                  <div className="kpi-box">
                    <div className="kpi-label">Total Produzido</div>
                    <div className="kpi-value">{formatNumber(metricas.quantidade_total)}</div>
                    <div className="kpi-meta">
                      Atingimento: {formatPercent(metricas.atingimento_pct)}
                    </div>
                  </div>
                  <div className="kpi-box">
                    <div className="kpi-label">Pecas Aprovadas</div>
                    <div className="kpi-value" style={{ color: "var(--color-success)" }}>
                      {formatNumber(metricas.quantidade_aprovada)}
                    </div>
                    <div className="kpi-meta">Producao conforme</div>
                  </div>
                  <div className="kpi-box">
                    <div className="kpi-label">Pecas Refugadas</div>
                    <div
                      className="kpi-value"
                      style={{
                        color:
                          metricas.quantidade_refugada > 0
                            ? "var(--color-error)"
                            : "var(--color-text)",
                      }}
                    >
                      {formatNumber(metricas.quantidade_refugada)}
                    </div>
                    <div className="kpi-meta">
                      Indice de refugo: {formatPercent(metricas.indice_refugo_pct)}
                    </div>
                  </div>
                  <div className="kpi-box">
                    <div className="kpi-label">Tempo Produtivo</div>
                    <div className="kpi-value">{formatDuration(metricas.tempo_produtivo_segundos)}</div>
                    <div className="kpi-meta">
                      Ciclo medio:{" "}
                      {metricas.tempo_ciclo_medio_segundos !== null
                        ? `${metricas.tempo_ciclo_medio_segundos} s/pc`
                        : "—"}
                    </div>
                  </div>
                  <div className="kpi-box">
                    <div className="kpi-label">Tempo Parado</div>
                    <div className="kpi-value">{formatDuration(metricas.tempo_parado_segundos)}</div>
                    <div className="kpi-meta">
                      Paradas abertas: {metricas.paradas_em_andamento}
                    </div>
                  </div>
                </div>

                <div className="grid-2">
                  {/* Painel de identificacao da OP */}
                  <section className="panel">
                    <div className="panel-header">
                      <h2 className="panel-title">
                        <ClipboardList size={15} strokeWidth={1.9} />
                        Dados da Ordem de Producao
                      </h2>
                      <StatusBadge value={op.status} />
                    </div>
                    <div className="panel-body">
                      <div className="kv-grid">
                        <div className="kv-item">
                          <span className="kv-label">Numero da OP</span>
                          <span className="kv-value mono">{op.numero_op}</span>
                        </div>
                        <div className="kv-item">
                          <span className="kv-label">UID RFID Associado</span>
                          <span className="kv-value mono">{formatTextOrDash(op.uid_rfid)}</span>
                        </div>
                        <div className="kv-item">
                          <span className="kv-label">Produto / Peca</span>
                          <span className="kv-value">{op.produto}</span>
                        </div>
                        <div className="kv-item">
                          <span className="kv-label">Atualizada em</span>
                          <span className="kv-value num">{formatDateTime(op.atualizada_em)}</span>
                        </div>
                      </div>
                      <div className="kv-item" style={{ marginTop: 12 }}>
                        <span className="kv-label">Descricao do Processo</span>
                        <span className="kv-value">{formatTextOrDash(op.descricao)}</span>
                      </div>
                    </div>
                  </section>

                  {/* Painel de parametros do motor e confirmacao do dispositivo */}
                  <section className="panel">
                    <div className="panel-header">
                      <h2 className="panel-title">
                        <Settings size={15} strokeWidth={1.9} />
                        Configuracao do Motor e Estado do Comando
                      </h2>
                      {ultimoComando ? (
                        <StatusBadge value={ultimoComando.status} />
                      ) : (
                        <span className="badge badge-neutral">Sem comando enviado</span>
                      )}
                    </div>
                    <div className="panel-body">
                      <div className="kv-grid">
                        <div className="kv-item">
                          <span className="kv-label">Passos / Volta</span>
                          <span className="kv-value num">
                            {formatNumber(op.motor_passos_por_volta)}
                          </span>
                        </div>
                        <div className="kv-item">
                          <span className="kv-label">Microsteps</span>
                          <span className="kv-value num">{formatNumber(op.motor_microsteps)}</span>
                        </div>
                        <div className="kv-item">
                          <span className="kv-label">Velocidade</span>
                          <span className="kv-value num">{formatNumber(op.motor_velocidade)}</span>
                        </div>
                        <div className="kv-item">
                          <span className="kv-label">Aceleracao</span>
                          <span className="kv-value num">{formatNumber(op.motor_aceleracao)}</span>
                        </div>
                        <div className="kv-item">
                          <span className="kv-label">Sentido</span>
                          <span className="kv-value">{formatTextOrDash(op.motor_sentido)}</span>
                        </div>
                        <div className="kv-item">
                          <span className="kv-label">Dispositivo Destino</span>
                          <span className="kv-value mono">
                            {ultimoComando ? ultimoComando.device_id : "—"}
                          </span>
                        </div>
                      </div>

                      {ultimoComando && (
                        <div
                          style={{
                            marginTop: 12,
                            paddingTop: 10,
                            borderTop: "1px solid var(--color-border-light)",
                            fontSize: 12,
                            color: "var(--color-text-secondary)",
                          }}
                        >
                          <div>
                            <strong>Comando:</strong>{" "}
                            <span className="mono">{ultimoComando.command_id}</span> (v
                            {ultimoComando.config_version})
                          </div>
                          <div>
                            <strong>Retorno do dispositivo:</strong>{" "}
                            {ultimoComando.ack_message || "Aguardando confirmacao do ESP32."}
                          </div>
                          <div>
                            <strong>Confirmado em:</strong> {formatDateTime(ultimoComando.acked_at)}
                          </div>
                        </div>
                      )}
                    </div>
                  </section>
                </div>

                {/* Historico de periodos e paradas da OP atual */}
                <div className="grid-2">
                  <section className="panel">
                    <div className="panel-header">
                      <h2 className="panel-title">
                        <Activity size={15} strokeWidth={1.9} />
                        Periodos de Producao da OP ({results.length})
                      </h2>
                    </div>
                    <div className="panel-body no-pad">
                      {results.length === 0 ? (
                        <div className="empty-state">
                          Nenhum periodo de producao registrado para esta OP ate o momento.
                        </div>
                      ) : (
                        <div className="table-wrap">
                          <table className="erp-table">
                            <thead>
                              <tr>
                                <th>Inicio</th>
                                <th>Fim</th>
                                <th className="text-right">Aprovadas</th>
                                <th className="text-right">Refugadas</th>
                                <th className="text-right">Tempo Prod.</th>
                              </tr>
                            </thead>
                            <tbody>
                              {results.map((r) => (
                                <tr key={r.id}>
                                  <td className="num">{formatDateTime(r.inicio_periodo)}</td>
                                  <td className="num">{formatDateTime(r.fim_periodo)}</td>
                                  <td className="text-right num">{r.quantidade_aprovada}</td>
                                  <td className="text-right num">{r.quantidade_refugada}</td>
                                  <td className="text-right num">
                                    {formatDuration(r.tempo_produtivo_segundos)}
                                  </td>
                                </tr>
                              ))}
                            </tbody>
                          </table>
                        </div>
                      )}
                    </div>
                  </section>

                  <section className="panel">
                    <div className="panel-header">
                      <h2 className="panel-title">
                        <Clock size={15} strokeWidth={1.9} />
                        Eventos de Parada da OP ({stops.length})
                      </h2>
                    </div>
                    <div className="panel-body no-pad">
                      {stops.length === 0 ? (
                        <div className="empty-state">
                          Nenhum evento de parada registrado para esta OP.
                        </div>
                      ) : (
                        <div className="table-wrap">
                          <table className="erp-table">
                            <thead>
                              <tr>
                                <th>Motivo</th>
                                <th>Inicio</th>
                                <th>Termino</th>
                                <th className="text-right">Duracao</th>
                              </tr>
                            </thead>
                            <tbody>
                              {stops.map((s) => (
                                <tr key={s.id}>
                                  <td>
                                    <strong>{s.motivo}</strong>
                                    {s.observacao && (
                                      <div style={{ fontSize: 11, color: "var(--color-text-secondary)" }}>
                                        {s.observacao}
                                      </div>
                                    )}
                                  </td>
                                  <td className="num">{formatDateTime(s.inicio_parada)}</td>
                                  <td className="num">
                                    {s.fim_parada ? (
                                      formatDateTime(s.fim_parada)
                                    ) : (
                                      <span className="badge badge-warning">Em andamento</span>
                                    )}
                                  </td>
                                  <td className="text-right num">
                                    {formatDuration(s.duracao_segundos)}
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

            {/* Dispositivos e ultimas leituras RFID */}
            <div className="grid-2">
              <section className="panel">
                <div className="panel-header">
                  <h2 className="panel-title">
                    <Cpu size={15} strokeWidth={1.9} />
                    Dispositivos ESP32 Conectados ({devices.length})
                  </h2>
                </div>
                <div className="panel-body no-pad">
                  {devices.length === 0 ? (
                    <div className="empty-state">Nenhum dispositivo ESP32 detectado ate o momento.</div>
                  ) : (
                    <div className="table-wrap">
                      <table className="erp-table">
                        <thead>
                          <tr>
                            <th>Dispositivo</th>
                            <th>Tipo</th>
                            <th>Estado</th>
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
                              <td className="num">{formatDateTime(d.last_seen_at)}</td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  )}
                </div>
              </section>

              <section className="panel">
                <div className="panel-header">
                  <h2 className="panel-title">
                    <Radio size={15} strokeWidth={1.9} />
                    Ultimas Leituras RFID ({rfidHistory.length})
                  </h2>
                </div>
                <div className="panel-body no-pad">
                  {rfidHistory.length === 0 ? (
                    <div className="empty-state">Nenhuma leitura RFID registrada no sistema.</div>
                  ) : (
                    <div className="table-wrap">
                      <table className="erp-table">
                        <thead>
                          <tr>
                            <th>Horario</th>
                            <th>UID RFID</th>
                            <th>OP</th>
                            <th>Resultado</th>
                          </tr>
                        </thead>
                        <tbody>
                          {rfidHistory.map((ev) => (
                            <tr key={ev.id}>
                              <td className="num">{formatDateTime(ev.received_at)}</td>
                              <td className="mono">{ev.uid_rfid}</td>
                              <td className="mono">{formatTextOrDash(ev.numero_op)}</td>
                              <td>
                                <StatusBadge value={ev.resultado} />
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
      </main>
    </div>
  );
}
