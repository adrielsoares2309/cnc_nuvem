import React, { useCallback, useEffect, useState } from "react";
import {
  AlertCircle,
  CheckCircle2,
  ChevronLeft,
  ChevronRight,
  History,
  Link as LinkIcon,
  RefreshCw,
  Search,
} from "lucide-react";
import { StatusBadge } from "../../components/StatusBadge";
import { api, ApiError, isValidHexUid, normalizeHexUidInput } from "../../services/api";
import type {
  EventoParada,
  EventoRfid,
  OpMetrics,
  OpStatus,
  OrdemProducao,
  ResultadoProducao,
} from "../../types/api";
import {
  formatDateTime,
  formatDuration,
  formatNumber,
  formatPercent,
  formatTextOrDash,
} from "../../utils/format";
import { useManagerRealtime } from "./GerenteLayout";

export function HistoricoPage(): React.ReactElement {
  const { version } = useManagerRealtime();

  const [ops, setOps] = useState<OrdemProducao[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const pageSize = 15;

  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState<OpStatus | "">("");

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  // Detalhes da OP selecionada
  const [selectedOp, setSelectedOp] = useState<OrdemProducao | null>(null);
  const [selectedMetrics, setSelectedMetrics] = useState<OpMetrics | null>(null);
  const [selectedResults, setSelectedResults] = useState<ResultadoProducao[]>([]);
  const [selectedStops, setSelectedStops] = useState<EventoParada[]>([]);
  const [selectedRfidEvents, setSelectedRfidEvents] = useState<EventoRfid[]>([]);
  const [detailLoading, setDetailLoading] = useState(false);

  // Associacao RFID e alteracao de estado
  const [newUid, setNewUid] = useState("");
  const [actionFeedback, setActionFeedback] = useState<{
    type: "success" | "error";
    text: string;
  } | null>(null);

  const loadList = useCallback(async () => {
    try {
      const data = await api.listOps({
        search: search.trim() || undefined,
        status: statusFilter || undefined,
        page,
        page_size: pageSize,
      });
      setOps(data.items);
      setTotal(data.total);
      setError(null);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Erro ao consultar historico de OPs.");
    } finally {
      setLoading(false);
    }
  }, [page, search, statusFilter]);

  useEffect(() => {
    loadList();
  }, [loadList, version]);

  const loadDetail = useCallback(async (op: OrdemProducao) => {
    setDetailLoading(true);
    setSelectedOp(op);
    setNewUid(op.uid_rfid || "");
    try {
      const [freshOp, met, res, stps, rfids] = await Promise.all([
        api.getOp(op.id),
        api.getOpMetrics(op.id),
        api.listProductionEvents(op.id, 30),
        api.listStops({ op_id: op.id, limit: 30 }),
        api.listRfidEvents({ op_id: op.id, limit: 20 }),
      ]);
      setSelectedOp(freshOp);
      setSelectedMetrics(met);
      setSelectedResults(res);
      setSelectedStops(stps);
      setSelectedRfidEvents(rfids);
    } catch {
      // Mantem estado basico se detalhe falhar
    } finally {
      setDetailLoading(false);
    }
  }, []);

  useEffect(() => {
    if (selectedOp) {
      loadDetail(selectedOp);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [version]);

  const handleStatusChange = async (op: OrdemProducao, targetStatus: OpStatus) => {
    setActionFeedback(null);
    try {
      const updated = await api.updateOp(op.id, { status: targetStatus });
      const extraNote =
        updated.status === "CONCLUIDA"
          ? " Tag RFID desvinculada e comando STOP enviado ao motor."
          : updated.status === "CANCELADA"
            ? " Comando STOP enviado ao motor."
            : "";
      setActionFeedback({
        type: "success",
        text: `Estado da OP ${updated.numero_op} atualizado para ${updated.status}.${extraNote}`,
      });
      await loadList();
      await loadDetail(updated);
    } catch (err) {
      setActionFeedback({
        type: "error",
        text: err instanceof ApiError ? err.message : "Erro ao alterar estado da OP.",
      });
    }
  };

  const handleAssociateRfid = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedOp) return;
    setActionFeedback(null);

    const norm = normalizeHexUidInput(newUid);
    if (!isValidHexUid(norm)) {
      setActionFeedback({
        type: "error",
        text: "UID hexadecimal invalido (4 a 32 caracteres 0-9/A-F em quantidade par).",
      });
      return;
    }

    try {
      const updated = await api.associateRfid(selectedOp.id, norm);
      setActionFeedback({
        type: "success",
        text: `UID ${updated.uid_rfid} associado a OP ${updated.numero_op}.`,
      });
      await loadList();
      await loadDetail(updated);
    } catch (err) {
      setActionFeedback({
        type: "error",
        text: err instanceof ApiError ? err.message : "Erro ao associar tag RFID.",
      });
    }
  };

  const totalPages = Math.max(1, Math.ceil(total / pageSize));

  return (
    <div>
      <div className="erp-page-header">
        <div>
          <h1 className="erp-page-title">
            <History size={18} strokeWidth={1.9} />
            Historico de Ordens de Producao
          </h1>
          <p className="erp-page-subtitle">
            Consulta real das OPs cadastradas no PostgreSQL, filtros operacionais e detalhes.
          </p>
        </div>

        <button type="button" className="btn btn-secondary btn-sm" onClick={loadList}>
          <RefreshCw size={14} strokeWidth={1.9} />
          Atualizar
        </button>
      </div>

      {error && (
        <div className="alert alert-error" role="alert">
          <AlertCircle size={16} strokeWidth={1.9} />
          <span>{error}</span>
        </div>
      )}

      <section className="panel">
        <div className="filter-bar">
          <div className="form-group" style={{ flex: "1 1 240px" }}>
            <label className="form-label" htmlFor="filter-search">
              Pesquisar (OP, Produto ou UID)
            </label>
            <input
              id="filter-search"
              type="text"
              className="form-input"
              placeholder="Buscar por numero da OP, produto ou UID..."
              value={search}
              onChange={(e) => {
                setSearch(e.target.value);
                setPage(1);
              }}
            />
          </div>

          <div className="form-group" style={{ width: 190 }}>
            <label className="form-label" htmlFor="filter-status">
              Situacao da OP
            </label>
            <select
              id="filter-status"
              className="form-select"
              value={statusFilter}
              onChange={(e) => {
                setStatusFilter(e.target.value as OpStatus | "");
                setPage(1);
              }}
            >
              <option value="">Todas</option>
              <option value="PENDENTE">Pendente</option>
              <option value="EM_ANDAMENTO">Em Andamento</option>
              <option value="CONCLUIDA">Concluida</option>
              <option value="CANCELADA">Cancelada</option>
            </select>
          </div>

          <button type="button" className="btn btn-primary btn-sm" onClick={loadList}>
            <Search size={14} strokeWidth={1.9} />
            Filtrar
          </button>
        </div>

        <div className="panel-body no-pad">
          {loading ? (
            <div className="empty-state">Carregando ordens de producao...</div>
          ) : ops.length === 0 ? (
            <div className="empty-state">
              Nenhuma ordem de producao encontrada para os filtros informados.
            </div>
          ) : (
            <div className="table-wrap">
              <table className="erp-table">
                <thead>
                  <tr>
                    <th>Numero OP</th>
                    <th>Produto</th>
                    <th>UID RFID</th>
                    <th className="text-right">Planejado</th>
                    <th>Estado</th>
                    <th>Criada em</th>
                  </tr>
                </thead>
                <tbody>
                  {ops.map((op) => (
                    <tr
                      key={op.id}
                      className={`clickable${selectedOp?.id === op.id ? " selected" : ""}`}
                      onClick={() => {
                        setActionFeedback(null);
                        loadDetail(op);
                      }}
                    >
                      <td className="mono" style={{ fontWeight: 600 }}>
                        {op.numero_op}
                      </td>
                      <td>{op.produto}</td>
                      <td className="mono">{formatTextOrDash(op.uid_rfid)}</td>
                      <td className="text-right num">{formatNumber(op.quantidade_planejada)}</td>
                      <td>
                        <StatusBadge value={op.status} />
                      </td>
                      <td className="num">{formatDateTime(op.criada_em)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}

          <div className="pagination-bar">
            <span>
              Total de registros: <strong>{total}</strong> (pagina {page} de {totalPages})
            </span>
            <div style={{ display: "flex", gap: 6 }}>
              <button
                type="button"
                className="btn btn-secondary btn-sm"
                disabled={page <= 1}
                onClick={() => setPage((p) => Math.max(1, p - 1))}
              >
                <ChevronLeft size={14} />
                Anterior
              </button>
              <button
                type="button"
                className="btn btn-secondary btn-sm"
                disabled={page >= totalPages}
                onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
              >
                Proxima
                <ChevronRight size={14} />
              </button>
            </div>
          </div>
        </div>
      </section>

      {/* Painel de Detalhes da OP selecionada */}
      {selectedOp && (
        <section className="panel">
          <div className="panel-header">
            <h2 className="panel-title">
              Detalhes da OP <span className="mono">{selectedOp.numero_op}</span>
            </h2>
            <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
              <StatusBadge value={selectedOp.status} />
              {selectedOp.status === "PENDENTE" && (
                <button
                  type="button"
                  className="btn btn-primary btn-sm"
                  onClick={() => handleStatusChange(selectedOp, "EM_ANDAMENTO")}
                >
                  Iniciar OP
                </button>
              )}
              {(selectedOp.status === "PENDENTE" || selectedOp.status === "EM_ANDAMENTO") && (
                <>
                  <button
                    type="button"
                    className="btn btn-secondary btn-sm"
                    onClick={() => handleStatusChange(selectedOp, "CONCLUIDA")}
                  >
                    Concluir OP
                  </button>
                  <button
                    type="button"
                    className="btn btn-danger btn-sm"
                    onClick={() => handleStatusChange(selectedOp, "CANCELADA")}
                  >
                    Cancelar OP
                  </button>
                </>
              )}
            </div>
          </div>

          <div className="panel-body">
            {actionFeedback && (
              <div
                className={`alert ${actionFeedback.type === "success" ? "alert-success" : "alert-error"}`}
              >
                {actionFeedback.type === "success" ? (
                  <CheckCircle2 size={15} />
                ) : (
                  <AlertCircle size={15} />
                )}
                <span>{actionFeedback.text}</span>
              </div>
            )}

            {detailLoading ? (
              <div className="empty-state">Carregando detalhes e indicadores da OP...</div>
            ) : (
              <>
                <div className="kv-grid" style={{ marginBottom: 14 }}>
                  <div className="kv-item">
                    <span className="kv-label">Produto</span>
                    <span className="kv-value">{selectedOp.produto}</span>
                  </div>
                  <div className="kv-item">
                    <span className="kv-label">UID RFID Atual</span>
                    <span className="kv-value mono">{formatTextOrDash(selectedOp.uid_rfid)}</span>
                  </div>
                  <div className="kv-item">
                    <span className="kv-label">Planejado / Produzido</span>
                    <span className="kv-value num">
                      {formatNumber(selectedOp.quantidade_planejada)} /{" "}
                      {selectedMetrics ? formatNumber(selectedMetrics.quantidade_total) : "—"}
                    </span>
                  </div>
                  <div className="kv-item">
                    <span className="kv-label">Aprovadas / Refugadas</span>
                    <span className="kv-value num">
                      {selectedMetrics
                        ? `${formatNumber(selectedMetrics.quantidade_aprovada)} / ${formatNumber(selectedMetrics.quantidade_refugada)} (${formatPercent(selectedMetrics.indice_refugo_pct)})`
                        : "—"}
                    </span>
                  </div>
                  <div className="kv-item">
                    <span className="kv-label">Tempo Produtivo / Parado</span>
                    <span className="kv-value num">
                      {selectedMetrics
                        ? `${formatDuration(selectedMetrics.tempo_produtivo_segundos)} / ${formatDuration(selectedMetrics.tempo_parado_segundos)}`
                        : "—"}
                    </span>
                  </div>
                  <div className="kv-item">
                    <span className="kv-label">Motor (Passos / Vel / Sentido)</span>
                    <span className="kv-value num">
                      {formatNumber(selectedOp.motor_passos_por_volta)} /{" "}
                      {formatNumber(selectedOp.motor_velocidade)} /{" "}
                      {formatTextOrDash(selectedOp.motor_sentido)}
                    </span>
                  </div>
                </div>

                {/* Associar / atualizar tag RFID enquanto OP nao encerrada */}
                {(selectedOp.status === "PENDENTE" || selectedOp.status === "EM_ANDAMENTO") && (
                  <form
                    onSubmit={handleAssociateRfid}
                    style={{
                      display: "flex",
                      gap: 8,
                      alignItems: "center",
                      marginBottom: 14,
                      paddingTop: 10,
                      borderTop: "1px solid var(--color-border-light)",
                    }}
                  >
                    <label
                      htmlFor="assoc-uid"
                      className="form-label"
                      style={{ whiteSpace: "nowrap" }}
                    >
                      Associar/Atualizar UID RFID:
                    </label>
                    <input
                      id="assoc-uid"
                      type="text"
                      className="form-input mono"
                      style={{ maxWidth: 260 }}
                      placeholder="Ex: 04A1B2C3"
                      value={newUid}
                      onChange={(e) => setNewUid(e.target.value)}
                    />
                    <button type="submit" className="btn btn-primary btn-sm">
                      <LinkIcon size={14} />
                      Salvar Associacao
                    </button>
                  </form>
                )}

                <div className="grid-2">
                  <div>
                    <h3 style={{ fontSize: 12.5, margin: "0 0 6px" }}>
                      Periodos de Resultado ({selectedResults.length})
                    </h3>
                    {selectedResults.length === 0 ? (
                      <div className="empty-state" style={{ padding: 10 }}>
                        Sem registros de producao.
                      </div>
                    ) : (
                      <table className="erp-table">
                        <thead>
                          <tr>
                            <th>Inicio</th>
                            <th className="text-right">Aprov.</th>
                            <th className="text-right">Refug.</th>
                            <th className="text-right">Produtivo</th>
                          </tr>
                        </thead>
                        <tbody>
                          {selectedResults.map((r) => (
                            <tr key={r.id}>
                              <td className="num">{formatDateTime(r.inicio_periodo)}</td>
                              <td className="text-right num">{r.quantidade_aprovada}</td>
                              <td className="text-right num">{r.quantidade_refugada}</td>
                              <td className="text-right num">
                                {formatDuration(r.tempo_produtivo_segundos)}
                              </td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    )}
                  </div>

                  <div>
                    <h3 style={{ fontSize: 12.5, margin: "0 0 6px" }}>
                      Leituras RFID ({selectedRfidEvents.length}) &amp; Paradas ({selectedStops.length})
                    </h3>
                    {selectedRfidEvents.length === 0 ? (
                      <div className="empty-state" style={{ padding: 10 }}>
                        Nenhuma leitura RFID vinculada.
                      </div>
                    ) : (
                      <table className="erp-table">
                        <thead>
                          <tr>
                            <th>Horario</th>
                            <th>Dispositivo</th>
                            <th>Resultado</th>
                          </tr>
                        </thead>
                        <tbody>
                          {selectedRfidEvents.slice(0, 8).map((ev) => (
                            <tr key={ev.id}>
                              <td className="num">{formatDateTime(ev.received_at)}</td>
                              <td className="mono">{ev.device_id}</td>
                              <td>
                                <StatusBadge value={ev.resultado} />
                              </td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    )}
                  </div>
                </div>
              </>
            )}
          </div>
        </section>
      )}
    </div>
  );
}
