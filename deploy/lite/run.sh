#!/bin/bash
# PM2가 부르는 실행 파일. 설정은 $NYANG_BASE/config/env (0600)에서 읽어요. AI를 부르지 않아요.
set -euo pipefail
: "${NYANG_BASE:?}"
set -a; . "$NYANG_BASE/config/env"; set +a
export PYTHONPATH="$NYANG_BASE/current/services/api" PYTHONDONTWRITEBYTECODE=1 MALLOC_ARENA_MAX=2
PY="$NYANG_BASE/venv/bin/python"
case "${1:-api}" in
  api)
    if [ "${NYANG_AGENT_MODE:-embedded}" = embedded ]; then
      exec "$PY" -s -m nyang_studio serve --host 127.0.0.1 --port "${NYANG_API_PORT:-8787}" --with-agent-link
    else
      exec "$PY" -s -m nyang_studio serve --host 127.0.0.1 --port "${NYANG_API_PORT:-8787}"
    fi ;;
  agent) exec "$PY" -s -m nyang_studio agent-link --port "${NYANG_AGENT_PORT:-8788}" ;;
  *) echo "api | agent" >&2; exit 2 ;;
esac
