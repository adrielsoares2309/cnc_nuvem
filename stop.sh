#!/usr/bin/env bash
set -euo pipefail

PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
RUNTIME_DIR="$PROJECT_DIR/.runtime"
PID_FILE="$RUNTIME_DIR/backend.pid"
TUNNEL_PID_FILE="$RUNTIME_DIR/cloudflared.pid"
TUNNEL_URL_FILE="$RUNTIME_DIR/cloudflare-url"
BACKEND_CONTAINER="cnc-cloud-backend"
FRONTEND_CONTAINER="cnc-cloud-frontend"

echo "Encerrando aplicacao CNC em Nuvem..."

if [[ -f "$TUNNEL_PID_FILE" ]]; then
  TUNNEL_PID="$(cat "$TUNNEL_PID_FILE" 2>/dev/null || true)"
  if [[ "$TUNNEL_PID" =~ ^[0-9]+$ ]] && kill -0 "$TUNNEL_PID" 2>/dev/null; then
    TUNNEL_CMD="$(ps -p "$TUNNEL_PID" -o args= 2>/dev/null || true)"
    if [[ "$TUNNEL_CMD" == *cloudflared* ]]; then
      kill "$TUNNEL_PID" 2>/dev/null || true
      echo "Cloudflare Tunnel encerrado (PID $TUNNEL_PID)."
    fi
  fi
  rm -f "$TUNNEL_PID_FILE" "$TUNNEL_URL_FILE"
fi

if [[ -f "$PID_FILE" ]]; then
  PID="$(cat "$PID_FILE" 2>/dev/null || true)"
  if [[ -n "$PID" ]] && kill -0 "$PID" 2>/dev/null; then
    kill "$PID" 2>/dev/null || true
    echo "Processo local do backend encerrado (PID $PID)."
  fi
  rm -f "$PID_FILE"
fi

for CONTAINER in "$FRONTEND_CONTAINER" "$BACKEND_CONTAINER"; do
  if docker ps -a --format '{{.Names}}' | grep -qx "$CONTAINER"; then
    docker rm -f "$CONTAINER" >/dev/null
    echo "Container $CONTAINER encerrado."
  else
    echo "Container $CONTAINER nao estava em execucao."
  fi
done

echo "Aplicacao encerrada (PostgreSQL e Mosquitto do sistema foram mantidos ativos)."
