import React, { useState } from "react";
import { AlertCircle, Cpu, Lock, LogIn, User } from "lucide-react";
import { Navigate, useNavigate } from "react-router-dom";
import { useAuth } from "../../auth/AuthContext";
import { ApiError } from "../../services/api";

export function LoginPage(): React.ReactElement {
  const { user, loading, login } = useAuth();
  const navigate = useNavigate();

  const [usuario, setUsuario] = useState("");
  const [senha, setSenha] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  if (!loading && user) {
    return <Navigate to={user.perfil === "OPERADOR" ? "/operador" : "/gerente"} replace />;
  }

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setErrorMessage(null);

    const userTrim = usuario.trim();
    if (!userTrim || !senha) {
      setErrorMessage("Informe usuario e senha para acessar o sistema.");
      return;
    }

    setSubmitting(true);
    try {
      const authenticated = await login(userTrim, senha);
      if (authenticated.perfil === "OPERADOR") {
        navigate("/operador", { replace: true });
      } else if (authenticated.perfil === "GESTOR" || authenticated.perfil === "ADMIN") {
        navigate("/gerente", { replace: true });
      } else {
        setErrorMessage("Perfil de usuario sem permissao configurada.");
      }
    } catch (err) {
      if (err instanceof ApiError) {
        setErrorMessage(err.message);
      } else {
        setErrorMessage("Falha ao comunicar com o servidor de autenticacao.");
      }
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="login-page">
      <header className="erp-topbar">
        <div className="erp-topbar-brand">
          <Cpu size={18} strokeWidth={1.9} />
          <span>Sistema CNC em Nuvem</span>
          <span className="erp-topbar-sub">Supervisao e Rastreamento de OP por RFID</span>
        </div>
      </header>

      <main className="login-container">
        <div className="login-box">
          <div className="login-box-header">
            <h1>
              <Lock size={16} strokeWidth={1.9} />
              Autenticacao Corporativa
            </h1>
            <p>Informe suas credenciais cadastradas no sistema.</p>
          </div>

          <div className="login-box-body">
            {errorMessage && (
              <div className="alert alert-error" role="alert">
                <AlertCircle size={16} strokeWidth={1.9} style={{ flexShrink: 0, marginTop: 1 }} />
                <span>{errorMessage}</span>
              </div>
            )}

            <form onSubmit={handleSubmit} noValidate>
              <div className="form-group" style={{ marginBottom: 12 }}>
                <label className="form-label" htmlFor="login-usuario">
                  Usuario <span className="req">*</span>
                </label>
                <div style={{ position: "relative" }}>
                  <input
                    id="login-usuario"
                    type="text"
                    className="form-input"
                    autoComplete="username"
                    value={usuario}
                    onChange={(e) => setUsuario(e.target.value)}
                    disabled={submitting}
                    placeholder="Identificador de login"
                    autoFocus
                  />
                </div>
              </div>

              <div className="form-group" style={{ marginBottom: 16 }}>
                <label className="form-label" htmlFor="login-senha">
                  Senha <span className="req">*</span>
                </label>
                <input
                  id="login-senha"
                  type="password"
                  className="form-input"
                  autoComplete="current-password"
                  value={senha}
                  onChange={(e) => setSenha(e.target.value)}
                  disabled={submitting}
                  placeholder="Digite sua senha"
                />
              </div>

              <button
                type="submit"
                className="btn btn-primary"
                style={{ width: "100%", padding: "8px 12px" }}
                disabled={submitting}
              >
                <LogIn size={16} strokeWidth={1.9} />
                {submitting ? "Validando credenciais..." : "Entrar no Sistema"}
              </button>
            </form>

            <div
              style={{
                marginTop: 14,
                paddingTop: 10,
                borderTop: "1px solid var(--color-border-light)",
                fontSize: 11.5,
                color: "var(--color-text-secondary)",
                display: "flex",
                alignItems: "center",
                gap: 6,
              }}
            >
              <User size={14} strokeWidth={1.8} />
              <span>Acesso restrito a usuarios autenticados (Operador ou Gerente).</span>
            </div>
          </div>
        </div>
      </main>
    </div>
  );
}
