import React from "react";

type Variant = "neutral" | "primary" | "success" | "warning" | "error";

const STATUS_MAP: Record<string, { label: string; variant: Variant }> = {
  // OP status
  PENDENTE: { label: "Pendente", variant: "warning" },
  EM_ANDAMENTO: { label: "Em Andamento", variant: "primary" },
  CONCLUIDA: { label: "Concluida", variant: "success" },
  CANCELADA: { label: "Cancelada", variant: "error" },

  // Dispositivo
  ONLINE: { label: "Online", variant: "success" },
  OFFLINE: { label: "Offline", variant: "error" },
  UNKNOWN: { label: "Desconhecido", variant: "neutral" },

  // Comandos motor
  PENDING: { label: "Pendente", variant: "warning" },
  PUBLISHED: { label: "Publicado (Aguardando ACK)", variant: "primary" },
  APPLIED: { label: "Confirmado (Aplicado)", variant: "success" },
  REJECTED: { label: "Rejeitado", variant: "error" },
  TIMEOUT: { label: "Tempo Esgotado", variant: "error" },
  FAILED: { label: "Falha de Envio", variant: "error" },

  // RFID resultados
  OP_IDENTIFICADA: { label: "OP Identificada", variant: "success" },
  TAG_NAO_CADASTRADA: { label: "Tag Nao Cadastrada", variant: "warning" },
  OP_INCOMPATIVEL: { label: "OP Incompativel", variant: "error" },
  AGUARDANDO_LEITURA: { label: "Aguardando Leitura", variant: "neutral" },

  // Perfis
  OPERADOR: { label: "Operador", variant: "neutral" },
  GESTOR: { label: "Gerente de Processos", variant: "primary" },
  ADMIN: { label: "Administrador", variant: "primary" },
};

export function StatusBadge({
  value,
  customLabel,
}: {
  value: string;
  customLabel?: string;
}): React.ReactElement {
  const entry = STATUS_MAP[value] || { label: value, variant: "neutral" as Variant };
  return <span className={`badge badge-${entry.variant}`}>{customLabel || entry.label}</span>;
}
