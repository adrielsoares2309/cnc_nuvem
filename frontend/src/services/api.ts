import type {
  ComandoDispositivo,
  CurrentProcess,
  Dispositivo,
  EventoParada,
  EventoRfid,
  HealthStatus,
  LoginResponse,
  MotorConfigState,
  MotorSentido,
  OpMetrics,
  OpStatus,
  OrdemProducao,
  PaginatedOrdemProducao,
  PerfilUsuario,
  ProductionSummary,
  ResultadoProducao,
  UserSummary,
} from "../types/api";

const RAW_BASE = (import.meta.env.VITE_API_BASE_URL || "").trim().replace(/\/$/, "");
export const API_V1_BASE = `${RAW_BASE}/api/v1`;
const TOKEN_STORAGE_KEY = "cnc_cloud_access_token";

export class ApiError extends Error {
  status: number;
  code: string;
  details: unknown;

  constructor(status: number, code: string, message: string, details?: unknown) {
    super(message);
    this.status = status;
    this.code = code;
    this.details = details;
  }
}

let unauthorizedHandler: (() => void) | null = null;

export function setUnauthorizedHandler(handler: (() => void) | null): void {
  unauthorizedHandler = handler;
}

export function getStoredToken(): string | null {
  return sessionStorage.getItem(TOKEN_STORAGE_KEY);
}

export function setStoredToken(token: string | null): void {
  if (token) {
    sessionStorage.setItem(TOKEN_STORAGE_KEY, token);
  } else {
    sessionStorage.removeItem(TOKEN_STORAGE_KEY);
  }
}

async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
  const token = getStoredToken();
  const headers = new Headers(options.headers || {});
  if (!headers.has("Content-Type") && options.body) {
    headers.set("Content-Type", "application/json");
  }
  if (token) {
    headers.set("Authorization", `Bearer ${token}`);
  }

  let response: Response;
  try {
    response = await fetch(`${API_V1_BASE}${path}`, {
      ...options,
      headers,
    });
  } catch {
    throw new ApiError(
      0,
      "API_UNAVAILABLE",
      "Nao foi possivel comunicar com a API do servidor. Verifique se o backend esta ativo."
    );
  }

  let body: Record<string, unknown> | null = null;
  try {
    body = (await response.json()) as Record<string, unknown>;
  } catch {
    body = null;
  }

  if (!response.ok) {
    const errObj = (body?.error || {}) as Record<string, unknown>;
    const code = String(errObj.code || `HTTP_${response.status}`);
    const message = String(
      errObj.message || `Erro ao processar requisicao (HTTP ${response.status}).`
    );
    if (response.status === 401 && path !== "/auth/login" && unauthorizedHandler) {
      unauthorizedHandler();
    }
    throw new ApiError(response.status, code, message, errObj.details);
  }

  return body as T;
}

export const api = {
  health(): Promise<HealthStatus> {
    return request<HealthStatus>("/health");
  },

  login(usuario: string, senha: string): Promise<LoginResponse> {
    return request<LoginResponse>("/auth/login", {
      method: "POST",
      body: JSON.stringify({ usuario, senha }),
    });
  },

  me(): Promise<UserSummary> {
    return request<UserSummary>("/auth/me");
  },

  logout(): Promise<{ message: string }> {
    return request<{ message: string }>("/auth/logout", { method: "POST" });
  },

  listUsers(): Promise<UserSummary[]> {
    return request<UserSummary[]>("/users");
  },

  createUser(payload: {
    nome: string;
    usuario: string;
    senha: string;
    perfil: PerfilUsuario;
    ativo: boolean;
  }): Promise<UserSummary> {
    return request<UserSummary>("/users", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },

  updateUser(
    id: number,
    payload: { nome?: string; perfil?: PerfilUsuario; ativo?: boolean; senha?: string }
  ): Promise<UserSummary> {
    return request<UserSummary>(`/users/${id}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    });
  },

  listOps(params: {
    search?: string;
    status?: OpStatus | "";
    uid_rfid?: string;
    date_from?: string;
    date_to?: string;
    page?: number;
    page_size?: number;
  }): Promise<PaginatedOrdemProducao> {
    const qs = new URLSearchParams();
    if (params.search) qs.set("search", params.search);
    if (params.status) qs.set("status", params.status);
    if (params.uid_rfid) qs.set("uid_rfid", params.uid_rfid);
    if (params.date_from) qs.set("date_from", params.date_from);
    if (params.date_to) qs.set("date_to", params.date_to);
    if (params.page) qs.set("page", String(params.page));
    if (params.page_size) qs.set("page_size", String(params.page_size));
    const suffix = qs.toString() ? `?${qs.toString()}` : "";
    return request<PaginatedOrdemProducao>(`/ops${suffix}`);
  },

  getOp(id: number): Promise<OrdemProducao> {
    return request<OrdemProducao>(`/ops/${id}`);
  },

  createOp(payload: {
    numero_op: string;
    produto: string;
    descricao?: string | null;
    quantidade_planejada: number;
    uid_rfid?: string | null;
    motor_passos_por_volta?: number | null;
    motor_microsteps?: number | null;
    motor_velocidade?: number | null;
    motor_aceleracao?: number | null;
    motor_sentido?: MotorSentido | null;
  }): Promise<OrdemProducao> {
    return request<OrdemProducao>("/ops", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },

  updateOp(
    id: number,
    payload: {
      produto?: string;
      descricao?: string | null;
      quantidade_planejada?: number;
      uid_rfid?: string | null;
      status?: OpStatus;
      motor_passos_por_volta?: number | null;
      motor_microsteps?: number | null;
      motor_velocidade?: number | null;
      motor_aceleracao?: number | null;
      motor_sentido?: MotorSentido | null;
    }
  ): Promise<OrdemProducao> {
    return request<OrdemProducao>(`/ops/${id}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    });
  },

  getOpMetrics(id: number): Promise<OpMetrics> {
    return request<OpMetrics>(`/ops/${id}/metrics`);
  },

  associateRfid(op_id: number, uid_rfid: string): Promise<OrdemProducao> {
    return request<OrdemProducao>("/rfid/associations", {
      method: "POST",
      body: JSON.stringify({ op_id, uid_rfid }),
    });
  },

  getCurrentProcess(): Promise<CurrentProcess> {
    return request<CurrentProcess>("/rfid/current");
  },

  listRfidEvents(params: { op_id?: number; limit?: number } = {}): Promise<EventoRfid[]> {
    const qs = new URLSearchParams();
    if (params.op_id) qs.set("op_id", String(params.op_id));
    if (params.limit) qs.set("limit", String(params.limit));
    const suffix = qs.toString() ? `?${qs.toString()}` : "";
    return request<EventoRfid[]>(`/rfid/events${suffix}`);
  },

  getProductionSummary(): Promise<ProductionSummary> {
    return request<ProductionSummary>("/production/summary");
  },

  listProductionEvents(op_id?: number, limit = 50): Promise<ResultadoProducao[]> {
    const qs = new URLSearchParams({ limit: String(limit) });
    if (op_id) qs.set("op_id", String(op_id));
    return request<ResultadoProducao[]>(`/production/events?${qs.toString()}`);
  },

  getStopReasons(): Promise<{ motivos: string[] }> {
    return request<{ motivos: string[] }>("/production/stop-reasons");
  },

  listStops(params: { op_id?: number; only_open?: boolean; limit?: number } = {}): Promise<EventoParada[]> {
    const qs = new URLSearchParams();
    if (params.op_id) qs.set("op_id", String(params.op_id));
    if (params.only_open) qs.set("only_open", "true");
    if (params.limit) qs.set("limit", String(params.limit));
    const suffix = qs.toString() ? `?${qs.toString()}` : "";
    return request<EventoParada[]>(`/production/stops${suffix}`);
  },

  createStop(payload: {
    op_id: number;
    motivo: string;
    observacao?: string | null;
  }): Promise<EventoParada> {
    return request<EventoParada>("/production/stops", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },

  closeStop(stopId: number, observacao?: string | null): Promise<EventoParada> {
    return request<EventoParada>(`/production/stops/${stopId}/close`, {
      method: "PATCH",
      body: JSON.stringify({ observacao: observacao || null }),
    });
  },

  listDevices(): Promise<Dispositivo[]> {
    return request<Dispositivo[]>("/devices");
  },

  getMotorConfig(op_id?: number, device_id?: string): Promise<MotorConfigState> {
    const qs = new URLSearchParams();
    if (op_id) qs.set("op_id", String(op_id));
    if (device_id) qs.set("device_id", device_id);
    const suffix = qs.toString() ? `?${qs.toString()}` : "";
    return request<MotorConfigState>(`/motor/config${suffix}`);
  },

  updateMotorConfig(payload: {
    op_id: number;
    device_id?: string;
    motor_passos_por_volta: number;
    motor_microsteps: number;
    motor_velocidade: number;
    motor_aceleracao: number;
    motor_sentido: MotorSentido;
  }): Promise<MotorConfigState> {
    return request<MotorConfigState>("/motor/config", {
      method: "PUT",
      body: JSON.stringify(payload),
    });
  },

  listMotorCommands(params: { op_id?: number; device_id?: string; limit?: number } = {}): Promise<ComandoDispositivo[]> {
    const qs = new URLSearchParams();
    if (params.op_id) qs.set("op_id", String(params.op_id));
    if (params.device_id) qs.set("device_id", params.device_id);
    if (params.limit) qs.set("limit", String(params.limit));
    const suffix = qs.toString() ? `?${qs.toString()}` : "";
    return request<ComandoDispositivo[]>(`/motor/commands${suffix}`);
  },

  stopMotor(payload: {
    op_id?: number | null;
    device_id?: string;
    reason?: string;
  } = {}): Promise<ComandoDispositivo> {
    return request<ComandoDispositivo>("/motor/stop", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },
};

export function normalizeHexUidInput(raw: string): string {
  return raw.replace(/[\s:-]+/g, "").toUpperCase();
}

export function isValidHexUid(normalized: string): boolean {
  return /^[0-9A-F]{4,32}$/.test(normalized) && normalized.length % 2 === 0;
}
