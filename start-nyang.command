#!/bin/bash
# 냥's 작업실을 한 번에 켜요: 더블클릭하면 서버 + Mac Runner + 브라우저. 창을 닫거나 Ctrl+C를 누르면 꺼져요.
# AI 모델은 부르지 않아요. 화면에서 "모델 호출 켜기"를 하고 직접 보낸 것만 실행해요.
set -euo pipefail
cd "$(dirname "$0")"
export PATH="/opt/homebrew/bin:/usr/local/bin:$HOME/.local/bin:$PATH"
fail() { echo; echo "$1" >&2; if [ -t 0 ]; then read -r -p "엔터를 누르면 창을 닫아요." _ || true; fi; exit 1; }
ok_python() { command -v "$1" >/dev/null 2>&1 && "$1" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)' 2>/dev/null; }
if ! ok_python .venv/bin/python; then
  PY=""
  for c in "${PYTHON:-}" python3.14 python3.13 python3.12 python3.11 python3; do
    if [ -n "$c" ] && ok_python "$c"; then PY="$c"; break; fi
  done
  [ -n "$PY" ] || fail "Python 3.11 이상이 필요해요. https://www.python.org/downloads/ 에서 설치한 뒤 다시 더블클릭해 주세요."
  echo "처음이라 준비하고 있어요 (1분쯤 걸려요)…"
  "$PY" -m venv --clear .venv || fail "준비 폴더(.venv)를 만들지 못했어요."
fi
REQ=deploy/lite/requirements-lite.txt
if ! cmp -s "$REQ" .venv/installed.txt; then
  .venv/bin/python -m pip install --quiet --disable-pip-version-check -r "$REQ" \
    || fail "필요한 파일을 내려받지 못했어요. 인터넷 연결을 확인하고 다시 해 주세요."
  cp "$REQ" .venv/installed.txt
fi
export PYTHONPATH="$PWD/services/api:$PWD/runner"
.venv/bin/python -s -m nyang_studio start "$@" || fail "작업실이 멈췄어요. 위 글을 확인해 주세요."
