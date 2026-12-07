#!/usr/bin/env bash
set -euo pipefail

PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
RUNTIME_DIR="$PROJECT_DIR/.runtime"
mkdir -p "$RUNTIME_DIR"
TUNNEL_PID_FILE="$RUNTIME_DIR/cloudflared.pid"
TUNNEL_LOG_FILE="$RUNTIME_DIR/cloudflared.log"
TUNNEL_URL_FILE="$RUNTIME_DIR/cloudflare-url"
BACKEND_DIR="$PROJECT_DIR/backend"
FRONTEND_DIR="$PROJECT_DIR/frontend"
FIRMWARE_CONFIG="$PROJECT_DIR/firmware/config.h"

BACKEND_CONTAINER="cnc-cloud-backend"
FRONTEND_CONTAINER="cnc-cloud-frontend"
BACKEND_IMAGE="cnc-cloud-backend:latest"
FRONTEND_PORT="${FRONTEND_PORT:-5173}"
CLOUDFLARED_BIN="${CLOUDFLARED_BIN:-$(command -v cloudflared || true)}"

REBUILD_BACKEND=false
REBUILD_FRONTEND=false

show_help() {
  cat <<EOF
Uso: ./start.sh [opcoes]

Opcoes:
  --rebuild           Reconstroi a imagem Docker do backend e recompila o frontend.
  --rebuild-backend   Reconstroi apenas a imagem Docker do backend.
  --rebuild-frontend  Recompila apenas o bundle do frontend (React + Vite).
  -h, --help          Exibe esta ajuda.
EOF
}

for arg in "$@"; do
  case "$arg" in
    --rebuild)
      REBUILD_BACKEND=true
      REBUILD_FRONTEND=true
      ;;
    --rebuild-backend)
      REBUILD_BACKEND=true
      ;;
    --rebuild-frontend)
      REBUILD_FRONTEND=true
      ;;
    -h|--help)
      show_help
      exit 0
      ;;
    *)
      echo "ERRO: Opcao desconhecida '$arg'."
      show_help
      exit 1
      ;;
  esac
done

port_is_listening() {
  local port="$1"
  if command -v ss >/dev/null 2>&1; then
    ss -tln | grep -qE "[:.]${port}\b"
  else
    (echo >/dev/tcp/127.0.0.1/"$port") >/dev/null 2>&1
  fi
}

echo "============================================================"
echo "  Sistema CNC em Nuvem — Inicializacao Completa"
echo "============================================================"

# 1. Validar prerequisitos e servicos base do servidor
echo "[1/5] Verificando PostgreSQL (5432), Mosquitto (1883) e Docker..."
if ! command -v curl >/dev/null 2>&1; then
  echo "ERRO: 'curl' nao encontrado."
  exit 1
fi

if ! command -v docker >/dev/null 2>&1 || ! docker info >/dev/null 2>&1; then
  echo "ERRO: Docker nao esta disponivel ou sem permissao para o usuario atual."
  exit 1
fi

if ! port_is_listening 5432; then
  echo "ERRO: PostgreSQL nao esta escutando na porta 5432."
  echo "      Execute: sudo systemctl start postgresql"
  exit 1
fi

if ! port_is_listening 1883; then
  echo "ERRO: Mosquitto nao esta escutando na porta 1883."
  echo "      Execute: sudo systemctl start mosquitto"
  exit 1
fi

if [[ ! -f "$BACKEND_DIR/.env" ]]; then
  echo "ERRO: Arquivo backend/.env nao encontrado."
  echo "      Copie backend/.env.example para backend/.env e configure as credenciais."
  exit 1
fi

ENV_APP_PORT="$(grep -E '^APP_PORT=' "$BACKEND_DIR/.env" | tail -n1 | cut -d'=' -f2- | tr -d '[:space:]"'\''')"
BACKEND_PORT="${BACKEND_PORT:-${ENV_APP_PORT:-8001}}"
echo "      Servicos base ativos (porta da API: $BACKEND_PORT)."

# 2. Construir imagem do backend (se necessario) e aplicar migracoes Alembic
echo "[2/5] Preparando backend e aplicando migracoes Alembic (cnc_cloud)..."
if [[ "$REBUILD_BACKEND" == "true" ]] || ! docker image inspect "$BACKEND_IMAGE" >/dev/null 2>&1; then
  echo "      Construindo imagem Docker $BACKEND_IMAGE..."
  docker build -t "$BACKEND_IMAGE" "$BACKEND_DIR"
fi

if [[ -x "$BACKEND_DIR/.venv/bin/alembic" ]]; then
  (
    cd "$BACKEND_DIR"
    .venv/bin/alembic upgrade head
  )
else
  docker run --rm --network host --env-file "$BACKEND_DIR/.env" "$BACKEND_IMAGE" alembic upgrade head
fi

# 3. Iniciar backend FastAPI em container persistente
echo "[3/5] Iniciando backend FastAPI ($BACKEND_CONTAINER) na porta $BACKEND_PORT..."
docker rm -f "$BACKEND_CONTAINER" >/dev/null 2>&1 || true

# Garante que nao haja outro processo antigo (fora do Docker) ocupando a porta
if port_is_listening "$BACKEND_PORT"; then
  echo "ERRO: A porta $BACKEND_PORT ja esta ocupada por outro processo no host."
  echo "      Encerre o processo existente ou ajuste APP_PORT em backend/.env."
  exit 1
fi

docker run -d \
  --name "$BACKEND_CONTAINER" \
  --restart unless-stopped \
  --network host \
  --env-file "$BACKEND_DIR/.env" \
  -e APP_HOST=0.0.0.0 \
  -e APP_PORT="$BACKEND_PORT" \
  "$BACKEND_IMAGE" >/dev/null

BACKEND_HEALTH=""
for _ in $(seq 1 40); do
  if BACKEND_HEALTH="$(curl -fsS "http://127.0.0.1:${BACKEND_PORT}/health" 2>/dev/null)"; then
    break
  fi
  sleep 0.5
done

if [[ -z "$BACKEND_HEALTH" ]]; then
  echo "ERRO: Backend nao respondeu com HTTP 200 em http://127.0.0.1:${BACKEND_PORT}/health."
  echo "      Ultimos logs do container $BACKEND_CONTAINER:"
  docker logs --tail 30 "$BACKEND_CONTAINER" || true
  exit 1
fi
echo "      Backend ativo: $BACKEND_HEALTH"

# 4. Compilar (se necessario) e iniciar frontend ERP via Nginx/Docker
echo "[4/5] Iniciando frontend ERP ($FRONTEND_CONTAINER) na porta $FRONTEND_PORT..."
if [[ "$REBUILD_FRONTEND" == "true" || ! -f "$FRONTEND_DIR/dist/index.html" ]]; then
  echo "      Compilando frontend React + Vite (node:22-alpine)..."
  docker run --rm -u "$(id -u):$(id -g)" -e HOME=/tmp \
    -v "$FRONTEND_DIR:/app" -w /app node:22-alpine \
    sh -c "npm install --no-audit --no-fund && npm run build"
fi

docker rm -f "$FRONTEND_CONTAINER" >/dev/null 2>&1 || true
docker run -d \
  --name "$FRONTEND_CONTAINER" \
  --restart unless-stopped \
  --add-host=host.docker.internal:host-gateway \
  -p "${FRONTEND_PORT}:80" \
  -v "$FRONTEND_DIR/dist:/usr/share/nginx/html:ro" \
  -v "$FRONTEND_DIR/nginx.conf:/etc/nginx/conf.d/default.conf:ro" \
  nginx:1.27-alpine >/dev/null

# 5. Validar integracao completa (Frontend HTML + Proxy API + PostgreSQL + Mosquitto)
echo "[5/5] Validando integracao Frontend -> API -> PostgreSQL/Mosquitto..."
FRONTEND_OK=false
HEALTH_JSON=""
for _ in $(seq 1 30); do
  if curl -fsS "http://127.0.0.1:${FRONTEND_PORT}/" >/dev/null 2>&1 && \
     HEALTH_JSON="$(curl -fsS "http://127.0.0.1:${FRONTEND_PORT}/api/v1/health" 2>/dev/null)"; then
    FRONTEND_OK=true
    break
  fi
  sleep 0.5
done

if [[ "$FRONTEND_OK" != "true" ]]; then
  echo "ERRO: Falha ao validar o frontend ou proxy /api/v1/health na porta $FRONTEND_PORT."
  docker logs --tail 20 "$FRONTEND_CONTAINER" || true
  exit 1
fi

# Publica o frontend validado via Cloudflare Quick Tunnel (URL temporaria).
CLOUDFLARE_URL=""
if [[ -n "$CLOUDFLARED_BIN" ]]; then
  if [[ -f "$TUNNEL_PID_FILE" ]]; then
    OLD_TUNNEL_PID="$(cat "$TUNNEL_PID_FILE" 2>/dev/null || true)"
    if [[ "$OLD_TUNNEL_PID" =~ ^[0-9]+$ ]] && kill -0 "$OLD_TUNNEL_PID" 2>/dev/null; then
      OLD_TUNNEL_CMD="$(ps -p "$OLD_TUNNEL_PID" -o args= 2>/dev/null || true)"
      if [[ "$OLD_TUNNEL_CMD" == *cloudflared* ]]; then
        kill "$OLD_TUNNEL_PID" 2>/dev/null || true
      fi
    fi
  fi
  rm -f "$TUNNEL_PID_FILE" "$TUNNEL_URL_FILE"
  "$CLOUDFLARED_BIN" tunnel --no-autoupdate --url "http://127.0.0.1:${FRONTEND_PORT}" \
    >"$TUNNEL_LOG_FILE" 2>&1 &
  TUNNEL_PID=$!
  echo "$TUNNEL_PID" > "$TUNNEL_PID_FILE"

  for _ in $(seq 1 40); do
    if ! kill -0 "$TUNNEL_PID" 2>/dev/null; then
      break
    fi
    CLOUDFLARE_URL="$(grep -oE 'https://[a-zA-Z0-9-]+\.trycloudflare\.com' "$TUNNEL_LOG_FILE" | head -n1 || true)"
    if [[ -n "$CLOUDFLARE_URL" ]]; then
      break
    fi
    sleep 0.5
  done

  if [[ -n "$CLOUDFLARE_URL" ]]; then
    printf '%s\n' "$CLOUDFLARE_URL" > "$TUNNEL_URL_FILE"
  else
    echo "AVISO: Cloudflare Tunnel nao forneceu URL. Ultimas linhas do log:"
    tail -n 8 "$TUNNEL_LOG_FILE" || true
    rm -f "$TUNNEL_PID_FILE"
  fi
else
  echo "AVISO: cloudflared nao encontrado; frontend ficara acessivel apenas pelos enderecos locais."
fi

# Descobrir IPs de acesso (LAN/VM e Tailscale, ignorando bridges Docker 172.* e IPv6)
LAN_IP=""
TAILSCALE_IP=""
for ip in $(hostname -I 2>/dev/null || true); do
  [[ "$ip" == *:* ]] && continue
  [[ "$ip" == 127.* ]] && continue
  [[ "$ip" == 172.* ]] && continue
  if [[ "$ip" == 100.* && -z "$TAILSCALE_IP" ]]; then
    TAILSCALE_IP="$ip"
  elif [[ -z "$LAN_IP" ]]; then
    LAN_IP="$ip"
  fi
done

PRIMARY_IP="${LAN_IP:-${TAILSCALE_IP:-localhost}}"

USER_COUNT="$(
  docker exec "$BACKEND_CONTAINER" python -c "
from sqlalchemy import func, select
from app.database.session import SessionLocal
from app.models.usuario import Usuario
db = SessionLocal()
try:
    print(db.scalar(select(func.count(Usuario.id))) or 0)
finally:
    db.close()
" 2>/dev/null || echo "?"
)"

FW_BROKER_IP=""
if [[ -f "$FIRMWARE_CONFIG" ]]; then
  FW_BROKER_IP="$(grep -oE 'MQTT_BROKER_IP\s*=\s*"[^"]+"' "$FIRMWARE_CONFIG" | head -n1 | cut -d'"' -f2 || true)"
fi

echo ""
echo "============================================================"
echo "  APLICACAO ATIVA COM SUCESSO"
echo "============================================================"
echo "  Saude (API/DB/MQTT): $HEALTH_JSON"
echo ""
echo "  Frontend (local):      http://localhost:${FRONTEND_PORT}"
if [[ -n "$CLOUDFLARE_URL" ]]; then
  echo "  Frontend (Cloudflare): $CLOUDFLARE_URL"
fi
if [[ -n "$LAN_IP" ]]; then
  echo "  Frontend (rede/VM):    http://${LAN_IP}:${FRONTEND_PORT}"
fi
if [[ -n "$TAILSCALE_IP" ]]; then
  echo "  Frontend (Tailscale):  http://${TAILSCALE_IP}:${FRONTEND_PORT}"
fi
echo "  API Swagger Docs:      http://${PRIMARY_IP}:${BACKEND_PORT}/docs"
echo ""
if [[ "$HEALTH_JSON" != *'"mqtt":"connected"'* ]]; then
  echo "  AVISO: MQTT ainda nao apareceu como 'connected' no health check."
  echo "         Verifique: docker logs $BACKEND_CONTAINER"
  echo ""
fi
if [[ -n "$LAN_IP" && -n "$FW_BROKER_IP" && "$FW_BROKER_IP" != "$LAN_IP" ]]; then
  echo "  AVISO: IP atual da VM ($LAN_IP) difere de MQTT_BROKER_IP ($FW_BROKER_IP) em firmware/config.h."
  echo "         Atualize firmware/config.h antes de regravar o ESP32, se necessario."
  echo ""
fi
if [[ "$USER_COUNT" == "0" ]]; then
  echo "  AVISO: Nenhum usuario cadastrado ainda no PostgreSQL ($USER_COUNT)."
  echo "  Crie o primeiro usuario real antes de fazer login:"
  echo "    docker exec -it $BACKEND_CONTAINER python -m app.cli create-user --nome \"Gerente\" --usuario gestor --perfil GESTOR"
  echo "  (ou via venv local: cd $BACKEND_DIR && .venv/bin/python -m app.cli create-user --nome \"Gerente\" --usuario gestor --perfil GESTOR)"
  echo ""
fi
echo "  Opcoes uteis:"
echo "    Recompilar tudo:     ./start.sh --rebuild"
echo "    Logs do backend:     docker logs -f $BACKEND_CONTAINER"
echo "    Encerrar aplicacao:  ./stop.sh"
echo "============================================================"
