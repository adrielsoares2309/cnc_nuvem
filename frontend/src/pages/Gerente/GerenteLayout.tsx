import React, { createContext, useCallback, useContext, useState } from "react";
import { Activity, History, PlusSquare, Settings, Users } from "lucide-react";
import { NavLink, Outlet } from "react-router-dom";
import { AppTopbar } from "../../components/AppTopbar";
import { type RealtimeEnvelope, useRealtimeEvents } from "../../hooks/useRealtimeEvents";

interface RealtimeTickContextValue {
  version: number;
  lastEvent: RealtimeEnvelope | null;
}

const RealtimeTickContext = createContext<RealtimeTickContextValue>({
  version: 0,
  lastEvent: null,
});

export function useManagerRealtime(): RealtimeTickContextValue {
  return useContext(RealtimeTickContext);
}

export function GerenteLayout(): React.ReactElement {
  const [version, setVersion] = useState(0);
  const [lastEvent, setLastEvent] = useState<RealtimeEnvelope | null>(null);

  const handleEvent = useCallback((envelope: RealtimeEnvelope) => {
    if (envelope.event !== "system.connected") {
      setLastEvent(envelope);
      setVersion((v) => v + 1);
    }
  }, []);

  const { status: sseStatus } = useRealtimeEvents(handleEvent);

  return (
    <RealtimeTickContext.Provider value={{ version, lastEvent }}>
      <div className="erp-shell">
        <AppTopbar areaLabel="Gerenciamento de Processos" sseStatus={sseStatus} />

        <div className="erp-body">
          <aside className="erp-sidebar" aria-label="Navegacao do gerente">
            <div className="erp-sidebar-section">Operacao</div>
            <NavLink
              to="/gerente"
              end
              className={({ isActive }) => `erp-nav-item${isActive ? " active" : ""}`}
            >
              <Activity size={17} strokeWidth={1.85} />
              Acompanhamento
            </NavLink>
            <NavLink
              to="/gerente/cadastro-op"
              className={({ isActive }) => `erp-nav-item${isActive ? " active" : ""}`}
            >
              <PlusSquare size={17} strokeWidth={1.85} />
              Cadastro de OP
            </NavLink>
            <NavLink
              to="/gerente/historico"
              className={({ isActive }) => `erp-nav-item${isActive ? " active" : ""}`}
            >
              <History size={17} strokeWidth={1.85} />
              Historico de OPs
            </NavLink>

            <div className="erp-sidebar-section" style={{ marginTop: 8 }}>
              Automacao &amp; Acesso
            </div>
            <NavLink
              to="/gerente/motor"
              className={({ isActive }) => `erp-nav-item${isActive ? " active" : ""}`}
            >
              <Settings size={17} strokeWidth={1.85} />
              Motor de Passo
            </NavLink>
            <NavLink
              to="/gerente/usuarios"
              className={({ isActive }) => `erp-nav-item${isActive ? " active" : ""}`}
            >
              <Users size={17} strokeWidth={1.85} />
              Usuarios
            </NavLink>
          </aside>

          <main className="erp-main">
            <Outlet />
          </main>
        </div>
      </div>
    </RealtimeTickContext.Provider>
  );
}
