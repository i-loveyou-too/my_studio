#!/bin/bash
# 냥's 작업실 자동 실행 설치 (사용자가 직접 실행). 로그인할 때 서버와 Runner가 켜져요.
# - 설치하는 것: ~/Library/LaunchAgents/com.nyangstudio.*.plist (내 계정에만)
# - 모델 호출: 없음. 채팅 실행은 작업실 화면에서 "모델 호출 켜기"를 하고 직접 보낼 때만이에요.
# 옵션:  --chat  --notify  --allow-claude-transcripts  --agent-link [--public-host 이름]
#        --runner-only --server https://작업실주소  [--roots "폴더1 폴더2"]   ← 서버(냥핸드)에 작업실을 둘 때
set -euo pipefail
REPO="$(cd "$(dirname "$0")/../.." && pwd)"
NYANG_HOME="${NYANG_HOME:-$HOME/.nyang-studio}"
PYTHON="${PYTHON:-$REPO/.venv/bin/python}"
UI_DIR="${NYANG_UI_DIR:-$REPO/apps/web}"
AGENTS="$HOME/Library/LaunchAgents"
FLAGS=() ; AGENT_LINK=0 ; PUBLIC_HOST="" ; RUNNER_ONLY=0 ; SERVER="http://127.0.0.1:8787" ; ROOTS=""
while [ $# -gt 0 ]; do
  case "$1" in
    --chat|--notify|--allow-claude-transcripts) FLAGS+=("$1") ;;
    --agent-link) AGENT_LINK=1 ;;
    --public-host) shift; PUBLIC_HOST="$1" ;;
    --runner-only) RUNNER_ONLY=1 ;;
    --server) shift; SERVER="$1" ;;
    --roots) shift; ROOTS="$1" ;;
    *) echo "모르는 옵션: $1" >&2; exit 2 ;;
  esac
  shift
done
if [ "$RUNNER_ONLY" = 1 ] && [ ! -x "$PYTHON" ]; then PYTHON="$(command -v python3.12 || command -v python3)"; fi
[ -x "$PYTHON" ] || { echo "파이썬이 없어요: $PYTHON (docs/USER_STEPS.md를 먼저 봐 주세요)" >&2; exit 1; }
case "$SERVER" in
  https://*|http://127.0.0.1:*|http://localhost:*) ;;
  *) echo "서버 주소는 https:// 이어야 해요: $SERVER" >&2; exit 2 ;;
esac
"$PYTHON" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)' \
  || { echo "Python 3.11 이상이 필요해요 (지금: $("$PYTHON" -V 2>&1)). docs/USER_STEPS.md 1단계를 봐 주세요" >&2; exit 1; }
if [ "$RUNNER_ONLY" = 1 ]; then
  mkdir -p "$NYANG_HOME/logs" "$NYANG_HOME/worktrees"; chmod 700 "$NYANG_HOME"
  [ -s "$NYANG_HOME/runner-token" ] || { echo "$NYANG_HOME/runner-token이 없어요. 서버에서 받은 Runner 토큰을 먼저 넣어 주세요 (USER_STEPS M-3)" >&2; exit 1; }
  chmod 600 "$NYANG_HOME/runner-token"
else
  PYTHONPATH="$REPO/services/api" "$PYTHON" -s -c "import nyang_studio" \
    || { echo "nyang_studio를 불러올 수 없어요" >&2; exit 1; }
  PYTHONPATH="$REPO/services/api" NYANG_HOME="$NYANG_HOME" "$PYTHON" -s -m nyang_studio init
fi
mkdir -p "$AGENTS"
render() {  # template → plist; values come in through the environment and are XML-escaped
  NS_PYTHON="$PYTHON" NS_REPO="$REPO" NS_HOME="$NYANG_HOME" NS_UI="$UI_DIR" NS_PUBLIC="$PUBLIC_HOST" \
  NS_SERVER="$SERVER" NS_ROOTS="$ROOTS" \
  NS_FLAGS="${FLAGS[*]+"${FLAGS[*]}"}" NS_PATH="/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:$HOME/.local/bin" \
  "$PYTHON" -I -c '
import html, os, plistlib, sys
src, dst = sys.argv[1], sys.argv[2]
e = os.environ
vals = {"@PYTHON@": e["NS_PYTHON"], "@REPO@": e["NS_REPO"], "@NYANG_HOME@": e["NS_HOME"], "@UI_DIR@": e["NS_UI"],
        "@PATH@": e["NS_PATH"], "@PUBLIC_HOST@": e["NS_PUBLIC"], "@SERVER@": e["NS_SERVER"]}
s = open(src).read()
for k, v in vals.items():
    s = s.replace(k, html.escape(v))
allowed = {"--chat", "--notify", "--allow-claude-transcripts"}
flags = [f for f in e["NS_FLAGS"].split() if f in allowed]
roots = [html.escape(os.path.expanduser(r)) for r in e["NS_ROOTS"].split() if r]
extra = "".join(f"<string>{f}</string>" for f in flags)
if roots:
    extra += "<string>--roots</string>" + "".join(f"<string>{r}</string>" for r in roots)
s = s.replace("@RUNNER_FLAGS@", extra)
plistlib.loads(s.encode())
open(dst, "w").write(s)
' "$1" "$2"
}
UID_NUM="$(id -u)"
install_one() {
  local name="$1"
  local dst="$AGENTS/com.nyangstudio.$name.plist"
  render "$REPO/deploy/macos/com.nyangstudio.$name.plist.template" "$dst"
  chmod 644 "$dst"
  launchctl bootout "gui/$UID_NUM/com.nyangstudio.$name" 2>/dev/null || true
  launchctl bootstrap "gui/$UID_NUM" "$dst"
  echo "켜짐: com.nyangstudio.$name"
}
[ "$RUNNER_ONLY" = 1 ] || install_one server
install_one runner
if [ "$AGENT_LINK" = 1 ]; then install_one agentlink; fi
if [ "$RUNNER_ONLY" = 1 ]; then echo "끝. Runner가 $SERVER 에 연결해요 (로그: $NYANG_HOME/logs/runner.log)"
else echo "끝. 브라우저 연결: PYTHONPATH=$REPO/services/api $PYTHON -m nyang_studio pair"; fi
