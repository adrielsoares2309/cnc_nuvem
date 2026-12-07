#!/usr/bin/env bash
set -euo pipefail

PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
RUNTIME_DIR="$PROJECT_DIR/.runtime"
PID_FILE="$RUNTIME_DIR/backend.pid"
BACKEND_CONTAINER="cnc-cloud-backend"
FRONTEND_CONTAINER="cnc-cloud-frontend"

echo "Encerrando aplicacao CNC em Nuvem..."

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
