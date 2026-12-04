import React from "react";
import { Navigate } from "react-router-dom";
import { useAuth } from "../auth/AuthContext";
import type { PerfilUsuario } from "../types/api";

interface ProtectedRouteProps {
  allowedRoles?: PerfilUsuario[];
  children: React.ReactElement;
}

export function ProtectedRoute({
  allowedRoles,
  children,
}: ProtectedRouteProps): React.ReactElement {
  const { user, loading } = useAuth();

  if (loading) {
    return (
      <div className="login-page">
        <div className="login-container">
          <div className="panel" style={{ padding: "18px 24px" }}>
            Verificando sessao autenticada...
          </div>
        </div>
      </div>
    );
  }

  if (!user) {
    return <Navigate to="/login" replace />;
  }

  if (allowedRoles && !allowedRoles.includes(user.perfil)) {
    const fallback = user.perfil === "OPERADOR" ? "/operador" : "/gerente";
    return <Navigate to={fallback} replace />;
  }

  return children;
}
