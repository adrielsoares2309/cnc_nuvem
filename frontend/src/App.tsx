import React from "react";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { AuthProvider, useAuth } from "./auth/AuthContext";
import { ProtectedRoute } from "./routes/ProtectedRoute";
import { LoginPage } from "./pages/Login/LoginPage";
import { OperadorPage } from "./pages/Operador/OperadorPage";
import { GerenteLayout } from "./pages/Gerente/GerenteLayout";
import { ProcessoPage } from "./pages/Gerente/ProcessoPage";
import { CadastroOpPage } from "./pages/Gerente/CadastroOpPage";
import { HistoricoPage } from "./pages/Gerente/HistoricoPage";
import { MotorPage } from "./pages/Gerente/MotorPage";
import { UsuariosPage } from "./pages/Gerente/UsuariosPage";

function HomeRedirect(): React.ReactElement {
  const { user, loading } = useAuth();
  if (loading) {
    return (
      <div className="login-page">
        <div className="login-container">
          <div className="panel" style={{ padding: "18px 24px" }}>
            Carregando sessao...
          </div>
        </div>
      </div>
    );
  }
  if (!user) return <Navigate to="/login" replace />;
  return <Navigate to={user.perfil === "OPERADOR" ? "/operador" : "/gerente"} replace />;
}

export function App(): React.ReactElement {
  return (
    <AuthProvider>
      <BrowserRouter>
        <Routes>
          <Route path="/login" element={<LoginPage />} />
          <Route
            path="/operador"
            element={
              <ProtectedRoute allowedRoles={["OPERADOR", "GESTOR", "ADMIN"]}>
                <OperadorPage />
              </ProtectedRoute>
            }
          />
          <Route
            path="/gerente"
            element={
              <ProtectedRoute allowedRoles={["GESTOR", "ADMIN"]}>
                <GerenteLayout />
              </ProtectedRoute>
            }
          >
            <Route index element={<ProcessoPage />} />
            <Route path="cadastro-op" element={<CadastroOpPage />} />
            <Route path="historico" element={<HistoricoPage />} />
            <Route path="motor" element={<MotorPage />} />
            <Route path="usuarios" element={<UsuariosPage />} />
          </Route>
          <Route path="/" element={<HomeRedirect />} />
          <Route path="*" element={<HomeRedirect />} />
        </Routes>
      </BrowserRouter>
    </AuthProvider>
  );
}

export default App;
