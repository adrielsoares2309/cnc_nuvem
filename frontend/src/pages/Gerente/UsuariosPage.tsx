import React, { useCallback, useEffect, useState } from "react";
import { AlertCircle, CheckCircle2, UserPlus, Users } from "lucide-react";
import { StatusBadge } from "../../components/StatusBadge";
import { api, ApiError } from "../../services/api";
import type { PerfilUsuario, UserSummary } from "../../types/api";
import { formatDateTime } from "../../utils/format";

export function UsuariosPage(): React.ReactElement {
  const [users, setUsers] = useState<UserSummary[]>([]);
  const [loading, setLoading] = useState(true);
  const [feedback, setFeedback] = useState<{ type: "success" | "error"; text: string } | null>(null);

  const [nome, setNome] = useState("");
  const [usuario, setUsuario] = useState("");
  const [senha, setSenha] = useState("");
  const [perfil, setPerfil] = useState<PerfilUsuario>("OPERADOR");
  const [submitting, setSubmitting] = useState(false);

  const loadUsers = useCallback(async () => {
    try {
      const data = await api.listUsers();
      setUsers(data);
    } catch (err) {
      setFeedback({
        type: "error",
        text: err instanceof ApiError ? err.message : "Erro ao listar usuarios.",
      });
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadUsers();
  }, [loadUsers]);

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    setFeedback(null);
    if (!nome.trim() || !usuario.trim() || senha.length < 6) {
      setFeedback({
        type: "error",
        text: "Preencha nome, identificador de usuario e senha com minimo de 6 caracteres.",
      });
      return;
    }

    setSubmitting(true);
    try {
      const created = await api.createUser({
        nome: nome.trim(),
        usuario: usuario.trim(),
        senha,
        perfil,
        ativo: true,
      });
      setNome("");
      setUsuario("");
      setSenha("");
      setFeedback({
        type: "success",
        text: `Usuario '${created.usuario}' (${created.perfil}) cadastrado com sucesso.`,
      });
      await loadUsers();
    } catch (err) {
      setFeedback({
        type: "error",
        text: err instanceof ApiError ? err.message : "Erro ao cadastrar usuario.",
      });
    } finally {
      setSubmitting(false);
    }
  };

  const handleToggleAtivo = async (u: UserSummary) => {
    setFeedback(null);
    try {
      await api.updateUser(u.id, { ativo: !u.ativo });
      setFeedback({
        type: "success",
        text: `Usuario '${u.usuario}' ${!u.ativo ? "reativado" : "desativado"}.`,
      });
      await loadUsers();
    } catch (err) {
      setFeedback({
        type: "error",
        text: err instanceof ApiError ? err.message : "Erro ao atualizar status do usuario.",
      });
    }
  };

  return (
    <div>
      <div className="erp-page-header">
        <div>
          <h1 className="erp-page-title">
            <Users size={18} strokeWidth={1.9} />
            Gerenciamento de Usuarios e Perfis
          </h1>
          <p className="erp-page-subtitle">
            Contas reais autenticadas com hash Argon2id no PostgreSQL.
          </p>
        </div>
      </div>

      {feedback && (
        <div className={`alert ${feedback.type === "success" ? "alert-success" : "alert-error"}`}>
          {feedback.type === "success" ? <CheckCircle2 size={16} /> : <AlertCircle size={16} />}
          <span>{feedback.text}</span>
        </div>
      )}

      <section className="panel">
        <div className="panel-header">
          <h2 className="panel-title">Cadastrar Novo Usuario</h2>
        </div>
        <div className="panel-body">
          <form onSubmit={handleCreate} noValidate>
            <div className="form-grid">
              <div className="form-group">
                <label className="form-label" htmlFor="u-nome">
                  Nome Completo <span className="req">*</span>
                </label>
                <input
                  id="u-nome"
                  type="text"
                  className="form-input"
                  value={nome}
                  onChange={(e) => setNome(e.target.value)}
                  disabled={submitting}
                />
              </div>

              <div className="form-group">
                <label className="form-label" htmlFor="u-login">
                  Usuario (Login) <span className="req">*</span>
                </label>
                <input
                  id="u-login"
                  type="text"
                  className="form-input mono"
                  value={usuario}
                  onChange={(e) => setUsuario(e.target.value)}
                  disabled={submitting}
                />
              </div>

              <div className="form-group">
                <label className="form-label" htmlFor="u-senha">
                  Senha Inicial <span className="req">*</span>
                </label>
                <input
                  id="u-senha"
                  type="password"
                  className="form-input"
                  placeholder="Minimo 6 caracteres"
                  value={senha}
                  onChange={(e) => setSenha(e.target.value)}
                  disabled={submitting}
                />
              </div>

              <div className="form-group">
                <label className="form-label" htmlFor="u-perfil">
                  Perfil de Acesso <span className="req">*</span>
                </label>
                <select
                  id="u-perfil"
                  className="form-select"
                  value={perfil}
                  onChange={(e) => setPerfil(e.target.value as PerfilUsuario)}
                  disabled={submitting}
                >
                  <option value="OPERADOR">OPERADOR</option>
                  <option value="GESTOR">GESTOR</option>
                  <option value="ADMIN">ADMIN</option>
                </select>
              </div>
            </div>

            <div className="form-actions">
              <button type="submit" className="btn btn-primary" disabled={submitting}>
                <UserPlus size={15} strokeWidth={1.9} />
                {submitting ? "Cadastrando..." : "Cadastrar Usuario"}
              </button>
            </div>
          </form>
        </div>
      </section>

      <section className="panel">
        <div className="panel-header">
          <h2 className="panel-title">Usuarios Cadastrados ({users.length})</h2>
        </div>
        <div className="panel-body no-pad">
          {loading ? (
            <div className="empty-state">Carregando usuarios...</div>
          ) : users.length === 0 ? (
            <div className="empty-state">Nenhum usuario encontrado.</div>
          ) : (
            <div className="table-wrap">
              <table className="erp-table">
                <thead>
                  <tr>
                    <th>Nome</th>
                    <th>Usuario</th>
                    <th>Perfil</th>
                    <th>Situacao</th>
                    <th>Criado em</th>
                    <th className="text-right">Acao</th>
                  </tr>
                </thead>
                <tbody>
                  {users.map((u) => (
                    <tr key={u.id}>
                      <td>{u.nome}</td>
                      <td className="mono">{u.usuario}</td>
                      <td>
                        <StatusBadge value={u.perfil} />
                      </td>
                      <td>
                        <span className={`badge ${u.ativo ? "badge-success" : "badge-error"}`}>
                          {u.ativo ? "Ativo" : "Inativo"}
                        </span>
                      </td>
                      <td className="num">{formatDateTime(u.criada_em)}</td>
                      <td className="text-right">
                        <button
                          type="button"
                          className="btn btn-secondary btn-sm"
                          onClick={() => handleToggleAtivo(u)}
                        >
                          {u.ativo ? "Desativar" : "Reativar"}
                        </button>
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
