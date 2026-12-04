export type PerfilUsuario = "OPERADOR" | "GESTOR" | "ADMIN";
export type OpStatus = "PENDENTE" | "EM_ANDAMENTO" | "CONCLUIDA" | "CANCELADA";
export type MotorSentido = "HORARIO" | "ANTI_HORARIO";
export type DeviceStatus = "ONLINE" | "OFFLINE" | "UNKNOWN";
export type CommandStatus =
  | "PENDING"
  | "PUBLISHED"
  | "APPLIED"
  | "REJECTED"
  | "TIMEOUT"
  | "FAILED";

export interface UserSummary {
  id: number;
  nome: string;
  usuario: string;
  perfil: PerfilUsuario;
  ativo: boolean;
  criada_em: string;
  atualizada_em: string;
}

export interface LoginResponse {
  access_token: string;
  token_type: string;
  expires_at: string;
  user: UserSummary;
}

export interface OrdemProducao {
  id: number;
  numero_op: string;
  produto: string;
  descricao: string | null;
  quantidade_planejada: number;
  uid_rfid: string | null;
  motor_passos_por_volta: number | null;
  motor_microsteps: number | null;
  motor_velocidade: string | number | null;
  motor_aceleracao: string | number | null;
  motor_sentido: MotorSentido | null;
  status: OpStatus;
  criada_em: string;
  atualizada_em: string;
}

export interface PaginatedOrdemProducao {
  items: OrdemProducao[];
  total: number;
  page: number;
  page_size: number;
}

export interface ParadaPorMotivo {
  motivo: string;
  quantidade_paradas: number;
  total_segundos: number;
}

export interface OpMetrics {
  op_id: number;
  numero_op: string;
  produto: string;
  status: OpStatus;
  quantidade_planejada: number;
  quantidade_aprovada: number;
  quantidade_refugada: number;
  quantidade_total: number;
  atingimento_pct: number | null;
  indice_refugo_pct: number | null;
  tempo_produtivo_segundos: number;
  tempo_parado_segundos: number;
  paradas_em_andamento: number;
  tempo_ciclo_medio_segundos: number | null;
  disponibilidade_pct: number | null;
  disponibilidade_observacao: string;
  paradas_por_motivo: ParadaPorMotivo[];
}

export interface ProductionSummary {
  total_ops: number;
  ops_pendentes: number;
  ops_em_andamento: number;
  ops_concluidas: number;
  ops_canceladas: number;
  quantidade_planejada_total: number;
  quantidade_aprovada_total: number;
  quantidade_refugada_total: number;
  quantidade_produzida_total: number;
  indice_refugo_pct: number | null;
  tempo_produtivo_segundos_total: number;
  tempo_parado_segundos_total: number;
  paradas_em_andamento: number;
  dispositivos_online: number;
  dispositivos_total: number;
}

export interface ResultadoProducao {
  id: number;
  op_id: number;
  inicio_periodo: string;
  fim_periodo: string | null;
  quantidade_aprovada: number;
  quantidade_refugada: number;
  quantidade_total: number;
  tempo_produtivo_segundos: number;
  criado_em: string;
}

export interface EventoParada {
  id: number;
  op_id: number;
  inicio_parada: string;
  fim_parada: string | null;
  motivo: string;
  observacao: string | null;
  duracao_segundos: number | null;
  criado_em: string;
}

export interface EventoRfid {
  id: number;
  message_id: string | null;
  device_id: string;
  uid_rfid: string;
  op_id: number | null;
  numero_op: string | null;
  produto: string | null;
  resultado: "OP_IDENTIFICADA" | "TAG_NAO_CADASTRADA" | "OP_INCOMPATIVEL";
  detalhe: string | null;
  occurred_at: string | null;
  received_at: string;
}

export interface ComandoDispositivo {
  id: number;
  command_id: string;
  op_id: number | null;
  numero_op: string | null;
  device_id: string;
  config_version: number;
  command_type: string;
  topic: string;
  payload_json: Record<string, unknown>;
  status: CommandStatus;
  tentativas: number;
  ack_message: string | null;
  created_by_user_id: number | null;
  published_at: string | null;
  acked_at: string | null;
  criado_em: string;
  atualizado_em: string;
}

export interface CurrentProcess {
  estado: "AGUARDANDO_LEITURA" | "OP_IDENTIFICADA" | "TAG_NAO_CADASTRADA" | "OP_INCOMPATIVEL";
  evento_rfid: EventoRfid | null;
  ordem: OrdemProducao | null;
  metricas: OpMetrics | null;
  ultimo_comando_motor: ComandoDispositivo | null;
}

export interface Dispositivo {
  id: number;
  device_id: string;
  tipo: string;
  status: DeviceStatus;
  status_origem: string | null;
  last_seen_at: string | null;
  last_boot_id: string | null;
  last_sequence_number: number | null;
  ultimo_payload: Record<string, unknown> | null;
  criado_em: string;
  atualizado_em: string;
}

export interface MotorConfigState {
  op_id: number | null;
  numero_op: string | null;
  device_id: string;
  motor_passos_por_volta: number | null;
  motor_microsteps: number | null;
  motor_velocidade: string | number | null;
  motor_aceleracao: string | number | null;
  motor_sentido: MotorSentido | null;
  ultimo_comando: ComandoDispositivo | null;
}

export interface HealthStatus {
  status: string;
  database: string;
  mqtt: string;
}
