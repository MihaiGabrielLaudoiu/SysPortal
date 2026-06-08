#!/bin/bash
set -e

echo "[entrypoint] Iniciando Server Dashboard + Agent"

# Iniciar agente en background
python3 /app/agent.py &
AGENT_PID=$!
echo "[entrypoint] Agente PID: $AGENT_PID"

# Iniciar dashboard en foreground
exec python3 /app/app.py
