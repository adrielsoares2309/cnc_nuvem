import React, { useState } from "react";
import { AlertCircle, CheckCircle2, PlusSquare, Save } from "lucide-react";
import { Link } from "react-router-dom";
import { api, ApiError, isValidHexUid, normalizeHexUidInput } from "../../services/api";
import type { MotorSentido, OrdemProducao } from "../../types/api";

interface FormErrors {
  numero_op?: string;
  produto?: string;
  quantidade_planejada?: string;
  uid_rfid?: string;
  motor_passos_por_volta?: string;
  motor_microsteps?: string;
  motor_velocidade?: string;
  motor_aceleracao?: string;
}

export function CadastroOpPage(): React.ReactElement {
  const [numeroOp, setNumeroOp] = useState("");
  const [produto, setProduto] = useState("");
  const [descricao, setDescricao] = useState("");
  const [quantidadePlanejada, setQuantidadePlanejada] = useState("");
  const [uidRfid, setUidRfid] = useState("");

  const [motorPassos, setMotorPassos] = useState("");
  const [motorMicrosteps, setMotorMicrosteps] = useState("");
  const [motorVelocidade, setMotorVelocidade] = useState("");
  const [motorAceleracao, setMotorAceleracao] = useState("");
  const [motorSentido, setMotorSentido] = useState<MotorSentido | "">("");

  const [fieldErrors, setFieldErrors] = useState<FormErrors>({});
  const [submitting, setSubmitting] = useState(false);
  const [submitError, setSubmitError] = useState<string | null>(null);
  const [createdOp, setCreatedOp] = useState<OrdemProducao | null>(null);

  const normalizedUidPreview = uidRfid.trim() ? normalizeHexUidInput(uidRfid) : "";

  const validate = (): FormErrors => {
    const errors: FormErrors = {};
    if (!numeroOp.trim()) {
      errors.numero_op = "Informe o numero identificador da OP.";
    }
    if (!produto.trim()) {
      errors.produto = "Informe o nome ou identificacao do produto.";
    }
    const qtd = Number(quantidadePlanejada);
    if (!quantidadePlanejada || !Number.isInteger(qtd) || qtd <= 0) {
      errors.quantidade_planejada = "Informe uma quantidade inteira maior que zero.";
    }
    if (uidRfid.trim()) {
      const norm = normalizeHexUidInput(uidRfid);
      if (!isValidHexUid(norm)) {
        errors.uid_rfid =
          "UID invalido: informe entre 4 e 32 caracteres hexadecimais (0-9, A-F) em quantidade par.";
      }
    }
    if (motorPassos.trim()) {
      const val = Number(motorPassos);
      if (!Number.isInteger(val) || val <= 0) {
        errors.motor_passos_por_volta = "Informe um inteiro maior que zero.";
      }
    }
    if (motorMicrosteps.trim()) {
      const val = Number(motorMicrosteps);
      if (!Number.isInteger(val) || val <= 0) {
        errors.motor_microsteps = "Informe um inteiro maior que zero.";
      }
    }
    if (motorVelocidade.trim()) {
      const val = Number(motorVelocidade);
      if (Number.isNaN(val) || val < 0) {
        errors.motor_velocidade = "Informe um valor numerico maior ou igual a zero.";
      }
    }
    if (motorAceleracao.trim()) {
      const val = Number(motorAceleracao);
      if (Number.isNaN(val) || val < 0) {
        errors.motor_aceleracao = "Informe um valor numerico maior ou igual a zero.";
      }
    }
    return errors;
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setSubmitError(null);
    setCreatedOp(null);

    const errors = validate();
    setFieldErrors(errors);
    if (Object.keys(errors).length > 0) {
      return;
    }

    setSubmitting(true);
    try {
      const created = await api.createOp({
        numero_op: numeroOp.trim(),
        produto: produto.trim(),
        descricao: descricao.trim() || null,
        quantidade_planejada: Number(quantidadePlanejada),
        uid_rfid: normalizedUidPreview || null,
        motor_passos_por_volta: motorPassos.trim() ? Number(motorPassos) : null,
        motor_microsteps: motorMicrosteps.trim() ? Number(motorMicrosteps) : null,
        motor_velocidade: motorVelocidade.trim() ? Number(motorVelocidade) : null,
        motor_aceleracao: motorAceleracao.trim() ? Number(motorAceleracao) : null,
        motor_sentido: motorSentido || null,
      });

      setCreatedOp(created);
      setNumeroOp("");
      setProduto("");
      setDescricao("");
      setQuantidadePlanejada("");
      setUidRfid("");
      setMotorPassos("");
      setMotorMicrosteps("");
      setMotorVelocidade("");
      setMotorAceleracao("");
      setMotorSentido("");
      setFieldErrors({});
    } catch (err) {
      if (err instanceof ApiError) {
        setSubmitError(err.message);
        if (err.code === "UID_RFID_ALREADY_ASSOCIATED") {
          setFieldErrors((prev) => ({ ...prev, uid_rfid: err.message }));
        } else if (err.code === "OP_NUMBER_ALREADY_EXISTS") {
          setFieldErrors((prev) => ({ ...prev, numero_op: err.message }));
        }
      } else {
        setSubmitError("Erro inesperado ao enviar o cadastro da OP.");
      }
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div>
      <div className="erp-page-header">
        <div>
          <h1 className="erp-page-title">
            <PlusSquare size={18} strokeWidth={1.9} />
            Cadastro de Ordem de Producao
          </h1>
          <p className="erp-page-subtitle">
            Registra uma nova OP no PostgreSQL com associacao opcional de UID RFID e parametros do
            motor de passo.
          </p>
        </div>
      </div>

      {createdOp && (
        <div className="alert alert-success" role="status">
          <CheckCircle2 size={17} strokeWidth={1.9} style={{ flexShrink: 0, marginTop: 1 }} />
          <div>
            <strong>Ordem de producao cadastrada com sucesso!</strong> OP{" "}
            <span className="mono">{createdOp.numero_op}</span> ({createdOp.produto})
            {createdOp.uid_rfid && (
              <>
                {" "}
                — UID RFID: <span className="mono">{createdOp.uid_rfid}</span>
              </>
            )}
            .{" "}
            <Link to="/gerente/historico" style={{ fontWeight: 600, textDecoration: "underline" }}>
              Ver no Historico de OPs
            </Link>
          </div>
        </div>
      )}

      {submitError && (
        <div className="alert alert-error" role="alert">
          <AlertCircle size={17} strokeWidth={1.9} style={{ flexShrink: 0, marginTop: 1 }} />
          <span>{submitError}</span>
        </div>
      )}

      <form onSubmit={handleSubmit} noValidate>
        <section className="panel">
          <div className="panel-header">
            <h2 className="panel-title">Dados Cadastrais e Identificacao RFID</h2>
          </div>
          <div className="panel-body">
            <div className="form-grid">
              <div className="form-group">
                <label className="form-label" htmlFor="op-numero">
                  Numero da OP <span className="req">*</span>
                </label>
                <input
                  id="op-numero"
                  type="text"
                  className={`form-input mono${fieldErrors.numero_op ? " invalid" : ""}`}
                  placeholder="Ex: OP-2026-001"
                  maxLength={50}
                  value={numeroOp}
                  onChange={(e) => setNumeroOp(e.target.value)}
                  disabled={submitting}
                />
                {fieldErrors.numero_op && (
                  <span className="form-error">{fieldErrors.numero_op}</span>
                )}
              </div>

              <div className="form-group">
                <label className="form-label" htmlFor="op-produto">
                  Produto / Peca <span className="req">*</span>
                </label>
                <input
                  id="op-produto"
                  type="text"
                  className={`form-input${fieldErrors.produto ? " invalid" : ""}`}
                  placeholder="Identificacao descritiva do produto"
                  maxLength={150}
                  value={produto}
                  onChange={(e) => setProduto(e.target.value)}
                  disabled={submitting}
                />
                {fieldErrors.produto && <span className="form-error">{fieldErrors.produto}</span>}
              </div>

              <div className="form-group">
                <label className="form-label" htmlFor="op-qtd">
                  Quantidade Planejada <span className="req">*</span>
                </label>
                <input
                  id="op-qtd"
                  type="number"
                  min={1}
                  step={1}
                  className={`form-input num${fieldErrors.quantidade_planejada ? " invalid" : ""}`}
                  placeholder="Ex: 100"
                  value={quantidadePlanejada}
                  onChange={(e) => setQuantidadePlanejada(e.target.value)}
                  disabled={submitting}
                />
                {fieldErrors.quantidade_planejada && (
                  <span className="form-error">{fieldErrors.quantidade_planejada}</span>
                )}
              </div>

              <div className="form-group">
                <label className="form-label" htmlFor="op-uid">
                  UID Hexadecimal RFID
                </label>
                <input
                  id="op-uid"
                  type="text"
                  className={`form-input mono${fieldErrors.uid_rfid ? " invalid" : ""}`}
                  placeholder="Ex: 04A1B2C3 ou 04 A1 B2 C3"
                  maxLength={64}
                  value={uidRfid}
                  onChange={(e) => setUidRfid(e.target.value)}
                  disabled={submitting}
                />
                {normalizedUidPreview && !fieldErrors.uid_rfid && (
                  <span className="form-hint">
                    Forma canonica normalizada: <strong className="mono">{normalizedUidPreview}</strong>
                  </span>
                )}
                {!normalizedUidPreview && !fieldErrors.uid_rfid && (
                  <span className="form-hint">
                    Preserva zeros a esquerda; espacos/separadores sao removidos automaticamente.
                  </span>
                )}
                {fieldErrors.uid_rfid && <span className="form-error">{fieldErrors.uid_rfid}</span>}
              </div>

              <div className="form-group span-2">
                <label className="form-label" htmlFor="op-descricao">
                  Descricao / Observacoes do Processo
                </label>
                <textarea
                  id="op-descricao"
                  rows={2}
                  className="form-textarea"
                  placeholder="Informacoes complementares da ordem de producao"
                  value={descricao}
                  onChange={(e) => setDescricao(e.target.value)}
                  disabled={submitting}
                />
              </div>
            </div>
          </div>
        </section>

        <section className="panel">
          <div className="panel-header">
            <h2 className="panel-title">Parametros do Motor de Passo por OP (Opcional no Cadastro)</h2>
          </div>
          <div className="panel-body">
            <div className="form-grid">
              <div className="form-group">
                <label className="form-label" htmlFor="motor-passos">
                  Passos por Volta (motor_passos_por_volta)
                </label>
                <input
                  id="motor-passos"
                  type="number"
                  min={1}
                  step={1}
                  className={`form-input num${fieldErrors.motor_passos_por_volta ? " invalid" : ""}`}
                  placeholder="Referencia 28BYJ-48: 2048"
                  value={motorPassos}
                  onChange={(e) => setMotorPassos(e.target.value)}
                  disabled={submitting}
                />
                {fieldErrors.motor_passos_por_volta && (
                  <span className="form-error">{fieldErrors.motor_passos_por_volta}</span>
                )}
              </div>

              <div className="form-group">
                <label className="form-label" htmlFor="motor-microsteps">
                  Microsteps (motor_microsteps)
                </label>
                <input
                  id="motor-microsteps"
                  type="number"
                  min={1}
                  step={1}
                  className={`form-input num${fieldErrors.motor_microsteps ? " invalid" : ""}`}
                  placeholder="Ex: 1"
                  value={motorMicrosteps}
                  onChange={(e) => setMotorMicrosteps(e.target.value)}
                  disabled={submitting}
                />
                {fieldErrors.motor_microsteps && (
                  <span className="form-error">{fieldErrors.motor_microsteps}</span>
                )}
              </div>

              <div className="form-group">
                <label className="form-label" htmlFor="motor-velocidade">
                  Velocidade (motor_velocidade)
                </label>
                <input
                  id="motor-velocidade"
                  type="number"
                  min={0}
                  step="0.01"
                  className={`form-input num${fieldErrors.motor_velocidade ? " invalid" : ""}`}
                  placeholder="Informe conforme especificacao validada"
                  value={motorVelocidade}
                  onChange={(e) => setMotorVelocidade(e.target.value)}
                  disabled={submitting}
                />
                {fieldErrors.motor_velocidade && (
                  <span className="form-error">{fieldErrors.motor_velocidade}</span>
                )}
              </div>

              <div className="form-group">
                <label className="form-label" htmlFor="motor-aceleracao">
                  Aceleracao (motor_aceleracao)
                </label>
                <input
                  id="motor-aceleracao"
                  type="number"
                  min={0}
                  step="0.01"
                  className={`form-input num${fieldErrors.motor_aceleracao ? " invalid" : ""}`}
                  placeholder="Informe conforme especificacao validada"
                  value={motorAceleracao}
                  onChange={(e) => setMotorAceleracao(e.target.value)}
                  disabled={submitting}
                />
                {fieldErrors.motor_aceleracao && (
                  <span className="form-error">{fieldErrors.motor_aceleracao}</span>
                )}
              </div>

              <div className="form-group">
                <label className="form-label" htmlFor="motor-sentido">
                  Sentido de Rotacao (motor_sentido)
                </label>
                <select
                  id="motor-sentido"
                  className="form-select"
                  value={motorSentido}
                  onChange={(e) => setMotorSentido(e.target.value as MotorSentido | "")}
                  disabled={submitting}
                >
                  <option value="">Nao definido</option>
                  <option value="HORARIO">HORARIO</option>
                  <option value="ANTI_HORARIO">ANTI_HORARIO</option>
                </select>
              </div>
            </div>

            <div className="form-actions">
              <button type="submit" className="btn btn-primary" disabled={submitting}>
                <Save size={15} strokeWidth={1.9} />
                {submitting ? "Salvando OP..." : "Cadastrar Ordem de Producao"}
              </button>
              <Link to="/gerente/historico" className="btn btn-secondary">
                Cancelar
              </Link>
            </div>
          </div>
        </section>
      </form>
    </div>
  );
}
