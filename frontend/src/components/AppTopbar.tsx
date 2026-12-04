import React from "react";
import { Cpu, LogOut, User } from "lucide-react";
import { useNavigate } from "react-router-dom";
import { useAuth } from "../auth/AuthContext";
import type { SseStatus } from "../hooks/useRealtimeEvents";

interface AppTopbarProps {
  areaLabel: string;
  sseStatus: SseStatus;
  lastUpdateAt?: string | null;
}

export function AppTopbar({
  areaLabel,
  sseStatus,
}: AppTopbarProps): React.ReactElement {
  const { user, logout } = useAuth();
  const navigate = useNavigate();

  const handleLogout = async () => {
    await logout();
    navigate("/login", { replace: true });
  };

  const sseLabel =
    sseStatus === "connected"
      ? "Tempo real ativo"
      : sseStatus === "connecting"
        ? "Conectando..."
        : "Sem tempo real";

  const dotClass =
    sseStatus === "connected"
      ? "erp-conn-dot"
      : sseStatus === "connecting"
        ? "erp-conn-dot connecting"
        : "erp-conn-dot offline";

  return (
    <header className="erp-topbar">
      <div className="erp-topbar-brand">
        <Cpu size={18} strokeWidth={1.9} />
        <span>CNC em Nuvem</span>
        <span className="erp-topbar-sub">{areaLabel}</span>
      </div>

      <div className="erp-topbar-right">
        <span className="erp-conn-pill" title="Estado do canal SSE com o backend FastAPI">
          <span className={dotClass} />
          {sseLabel}
        </span>

        {user && (
          <div className="erp-user-info">
            <User size={15} strokeWidth={1.85} />
            <span>
              <strong>{user.nome}</strong> ({user.perfil})
            </span>
            <button type="button" className="btn btn-topbar" onClick={handleLogout}>
              <LogOut size={14} strokeWidth={1.85} />
              Sair
            </button>
          </div>
        )}
      </div>
    </header>
  );
}
