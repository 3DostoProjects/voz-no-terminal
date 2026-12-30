#!/usr/bin/env bash
# Voz no Terminal: liga o assistente
# Dostoiewsky Carvalho | DostoLab Tecnologia LTDA | https://dostolab.com.br
# Licença: veja o arquivo LICENSE
set -euo pipefail

# Entra no diretório onde o próprio script está (torna a pasta portátil)
cd "$(dirname "$0")"
source venv/bin/activate

# --admin: sobe o painel de administração junto (http://127.0.0.1:8787)
if [[ "${1:-}" == "--admin" ]]; then
  ADMIN_PORT="${ADMIN_PORT:-8787}"
  python3 -m uvicorn admin.app:app --host 127.0.0.1 --port "$ADMIN_PORT" --log-level warning &
  ADMIN_PID=$!
  trap 'kill "$ADMIN_PID" 2>/dev/null || true' EXIT
  echo "Painel de administração: http://127.0.0.1:$ADMIN_PORT"
fi

python3 app/voice_chat_loop.py
