#!/bin/bash
# 냥's 작업실 경량 배포: https://aimon.teamzsoft.com/nyangstudio/  (nginx + PM2 + Python venv, Docker 없음)
# 경림님 승인 후에만 실행해요.
#
#   check                       점검만 (아무것도 바꾸지 않음)
#   install                     설치 + PM2 시작. 127.0.0.1에서만 열리고, 바깥(nginx)은 아직 안 건드려요
#   verify                      공개 전 인증·권한 검사 (바꾸는 것 없음). 통과해야 publish가 돼요
#   publish                     기존 aimon HTTPS server 블록에 include 한 줄 추가 (백업 → nginx -t → reload → 바깥 확인)
#   unpublish                   그 한 줄만 빼기 (작업실 프로그램은 켜 둠)
#   nginx-restore [FILE]        nginx 사이트 파일을 publish 직전 백업으로 되돌리기
#   update | rollback [--with-data] | status | backup | uninstall | cli <명령>
#
# 지키는 것: 냥핸드·AIMON·오목 등 기존 location·인증서·PM2 앱을 건드리지 않아요. 기존 사이트 파일에는
# "# nyang-studio BEGIN … END" 세 줄만 넣고 빼요. nginx는 `nginx -t` 통과할 때만 reload(무중단)하고,
# 실패하면 바로 백업으로 되돌려요. PM2는 nyang-studio 이름만 다뤄요. AI 호출·예약 작업(cron)은 없어요.
set -euo pipefail

BASE="${NYANG_BASE:-/home/clover/nyang-studio}"
env_get() { if [ -r "$BASE/config/env" ]; then sed -n "s/^$1=//p" "$BASE/config/env" | tail -1; fi; }
# A value given on the command line wins, then the installed config/env, then the default.
HOST="${NYANG_PUBLIC_HOST:-$(env_get NYANG_PUBLIC_HOST)}"; HOST="${HOST:-aimon.teamzsoft.com}"
PATH_BASE="${NYANG_BASE_PATH:-$(env_get NYANG_BASE_PATH)}"; PATH_BASE="${PATH_BASE:-/nyangstudio}"
PUB_PORT="${NYANG_PUBLIC_PORT:-$(env_get NYANG_PUBLIC_PORT)}"; PUB_PORT="${PUB_PORT:-443}"
[[ "$PUB_PORT" =~ ^[0-9]+$ ]] || { echo "NYANG_PUBLIC_PORT는 숫자여야 해요" >&2; exit 2; }
if [ "$PUB_PORT" = 443 ]; then ORIGIN="https://$HOST"; else ORIGIN="https://$HOST:$PUB_PORT"; fi
SRC="$(cd "$(dirname "$0")/../.." && pwd)"
STUDIO_VERSION="$(PYTHONPATH="$SRC/services/api" python3 -c 'import nyang_studio;print(nyang_studio.__version__)' 2>/dev/null || echo unknown)"
API_PORT="${NYANG_API_PORT:-8787}"
AGENT_PORT="${NYANG_AGENT_PORT:-8788}"
SITE_DIR="${NYANG_NGINX_SITE_DIR:-/etc/nginx/sites-enabled}"
SNIPPET=/etc/nginx/snippets/nyang-studio.conf
RATE=/etc/nginx/conf.d/nyang-studio-ratelimit.conf
PROXY_INC=/etc/nginx/nyang-studio-proxy.inc
WEBROOT=/var/www/nyang-studio
NGX_BACKUP="$BASE/backups/nginx"
ATTACH="$SRC/deploy/lite/nginx_attach.py"
MIN_FREE_MB=250   # NYANG_CURL_EXTRA=-k only for a test server with a self-signed certificate

say()  { printf '\033[1m%s\033[0m\n' "$*"; }
warn() { printf '주의: %s\n' "$*" >&2; }
die()  { printf '멈춤: %s\n' "$*" >&2; exit 1; }
ask()  { local a; read -r -p "$1 [y/N] " a; [ "$a" = y ] || [ "$a" = Y ]; }
sud()  { echo "  sudo $*"; sudo "$@"; }
reload_nginx() { sud systemctl reload nginx 2>/dev/null || sud nginx -s reload; }

port_busy() { ss -ltnH "sport = :$1" 2>/dev/null | grep -q .; }
mem_avail_mb() { awk '/MemAvailable/ {print int($2/1024)}' /proc/meminfo; }
ours_running() { command -v pm2 >/dev/null && pm2 jlist 2>/dev/null | python3 -c 'import json,sys;print(any(a["name"].startswith("nyang-studio") for a in json.load(sys.stdin)))' 2>/dev/null | grep -q True; }
site_file() { sudo env NYANG_PUBLIC_PORT="$PUB_PORT" python3 "$ATTACH" find "$SITE_DIR" "$HOST"; }
local_curl() { curl -s --noproxy 127.0.0.1 -H "Host: $HOST" "$@"; }
pub_curl() { curl -s ${NYANG_CURL_EXTRA:-} --resolve "$HOST:$PUB_PORT:127.0.0.1" --noproxy "$HOST,127.0.0.1" "$@"; }
code_of() { pub_curl -o /dev/null -w '%{http_code}' "$ORIGIN$1" || true; }

# ------------------------------------------------------------------ check (read only)
check() {
  say "점검 (바꾸는 것 없음) — 버전 $STUDIO_VERSION → $ORIGIN$PATH_BASE/"
  echo "OS: $(. /etc/os-release && echo "$PRETTY_NAME")"
  python3 -c 'import sys;sys.exit(0 if sys.version_info>=(3,11) else 1)' || die "Python 3.11 이상이 필요해요 ($(python3 -V))"
  echo "Python: $(python3 -V)"
  python3 -c 'import ensurepip' 2>/dev/null || warn "python3-venv가 없어요 → install 때 'sudo apt install python3.12-venv'를 물어봐요"
  command -v nginx >/dev/null || die "nginx가 없어요"; echo "nginx: $(nginx -v 2>&1)"
  command -v pm2 >/dev/null || die "pm2가 없어요"; echo "pm2: $(pm2 -v)"
  for t in curl ss; do command -v "$t" >/dev/null || die "$t 명령이 없어요"; done
  grep -qE '^\s*include\s+/etc/nginx/conf\.d/\*\.conf' /etc/nginx/nginx.conf || warn "nginx.conf가 conf.d를 읽지 않아요 (횟수 제한 파일)"
  for p in "$API_PORT" "$AGENT_PORT"; do
    if port_busy "$p" && ! ours_running; then die "포트 $p을(를) 다른 프로그램이 써요"; fi
  done
  echo "포트: $API_PORT 비어 있음 (127.0.0.1에만 열어요)"
  local free; free=$(mem_avail_mb); echo "사용 가능 메모리: ${free}MB (작업실 예상 70MB 안팎)"
  [ "$free" -ge "$MIN_FREE_MB" ] || warn "사용 가능 메모리가 ${MIN_FREE_MB}MB보다 적어요"
  awk '/SwapTotal/ {t=$2} /SwapFree/ {f=$2} END {if (t>0 && f/t<0.2) print "주의: swap이 80% 넘게 차 있어요"}' /proc/meminfo >&2
  df -h "$(dirname "$BASE")" | tail -1 | awk '{print "디스크 남은 공간: "$4}'
  echo "기록: SQLite 파일 (메모리 추가 없음)"
  local f; f=$(site_file) || die "$HOST:$PUB_PORT의 HTTPS server 블록을 찾지 못했어요 (포트가 다르면 NYANG_PUBLIC_PORT=4433 처럼 붙여 주세요)"
  echo "nginx 사이트 파일: $f"
  if sudo env NYANG_PUBLIC_PORT="$PUB_PORT" python3 "$ATTACH" check "$f" "$HOST" "$PATH_BASE"; then echo "  $PATH_BASE 경로가 비어 있고, include 한 줄을 넣을 수 있어요"
  elif [ "${NYANG_NGINX_FORCE:-0}" = 1 ]; then warn "위 내용을 확인했다고 해서 계속해요 (NYANG_NGINX_FORCE=1)"
  else die "위 내용을 먼저 확인해 주세요"; fi
  sudo grep -nE '^\s*location\s' "$f" | sed 's/^/  기존 location (안 건드림): /' || true
  if sudo grep -qE "ssl_certificate\s+/etc/letsencrypt/live/$HOST/" "$f"; then echo "인증서: 기존 $HOST 인증서 그대로 써요 (새로 받지 않음)"; fi
  [ -d "$SRC/apps/web" ] || die "화면 폴더(apps/web)가 없어요. 통합 ZIP을 풀었는지 확인해 주세요"
  say "점검 끝"
}

# ------------------------------------------------------------------ pieces
write_env() {   # managed keys are rewritten; any other line already in config/env (e.g. NYANG_ALLOWED_ORIGINS) is kept
  umask 077
  local tmp; tmp=$(mktemp)
  local managed="NYANG_PUBLIC_HOST|NYANG_BASE_PATH|NYANG_PUBLIC_PORT|NYANG_DATA_DIR|NYANG_HOME|NYANG_BACKUP_DIR|NYANG_MASTER_KEY_FILE|NYANG_TRUSTED_PROXY|NYANG_API_PORT|NYANG_AGENT_PORT|NYANG_AGENT_MODE|NYANG_MAX_CONNECTIONS"
  local mode="${NYANG_AGENT_MODE:-$(env_get NYANG_AGENT_MODE)}"
  {
    echo "NYANG_PUBLIC_HOST=$HOST"
    echo "NYANG_BASE_PATH=$PATH_BASE"
    echo "NYANG_PUBLIC_PORT=$PUB_PORT"
    echo "NYANG_DATA_DIR=$BASE/data"
    echo "NYANG_HOME=$BASE/data"
    echo "NYANG_BACKUP_DIR=$BASE/backups"
    echo "NYANG_MASTER_KEY_FILE=$BASE/config/master_key"
    echo "NYANG_TRUSTED_PROXY=127.0.0.1"
    echo "NYANG_API_PORT=$API_PORT"
    echo "NYANG_AGENT_PORT=$AGENT_PORT"
    echo "NYANG_AGENT_MODE=${mode:-embedded}"
    echo "NYANG_MAX_CONNECTIONS=64"
  } > "$tmp"
  if [ -r "$BASE/config/env" ]; then
    local kept; kept=$(grep -vE "^($managed)=" "$BASE/config/env" | grep -E '^[A-Z_][A-Z0-9_]*=' || true)
    if [ -n "$kept" ]; then
      { echo "# kept from your earlier config/env"; echo "$kept"; } >> "$tmp"
      echo "  config/env: 직접 넣은 값을 그대로 둬요 → $(echo "$kept" | cut -d= -f1 | tr '\n' ' ')"
    fi
    cp -p "$BASE/config/env" "$BASE/config/env.bak"
  fi
  command install -m 600 "$tmp" "$BASE/config/env"; rm -f "$tmp"   # the binary, not the install() below
}

make_secrets() {
  umask 077
  [ -s "$BASE/config/master_key" ] || python3 -c "import base64,os;print(base64.urlsafe_b64encode(os.urandom(32)).decode())" > "$BASE/config/master_key"
  chmod 600 "$BASE/config/"*
}

venv_setup() {
  if [ ! -x "$BASE/venv/bin/python" ]; then
    if ! python3 -m venv "$BASE/venv" 2>/dev/null; then
      rm -rf "$BASE/venv"
      ask "python3.12-venv 패키지를 설치할까요? (sudo apt install python3.12-venv)" || die "가상환경을 만들 수 없어요"
      sud apt-get install -y python3.12-venv
      python3 -m venv "$BASE/venv"
    fi
  fi
  "$BASE/venv/bin/pip" install -q --upgrade pip
  "$BASE/venv/bin/pip" install -q -r "$SRC/deploy/lite/requirements-lite.txt"
}

place_release() {   # code → releases/<version>, current → it, screen → /var/www/nyang-studio/releases/<version>
  [[ "$STUDIO_VERSION" =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]] || die "버전을 읽지 못했어요 ($STUDIO_VERSION)"
  local rel="$BASE/releases/$STUDIO_VERSION"
  [ -e "$rel" ] && [ "${FORCE:-0}" != 1 ] && die "$rel이 이미 있어요 (같은 버전 재설치는 FORCE=1)"
  rm -rf "$rel.tmp" && mkdir -p "$rel.tmp"
  (cd "$SRC" && tar --exclude='./.venv' --exclude='__pycache__' -cf - .) | (cd "$rel.tmp" && tar -xf -)
  rm -rf "$rel" && mv "$rel.tmp" "$rel"
  local prev=""; [ -L "$BASE/current" ] && prev="$(readlink "$BASE/current")"
  if [ -n "$prev" ] && [ "$prev" != "$rel" ]; then echo "$prev" > "$BASE/.previous"; fi
  ln -sfn "$rel" "$BASE/current"
  sud mkdir -p "$WEBROOT/releases"
  sud rm -rf "$WEBROOT/releases/$STUDIO_VERSION.tmp"
  sud cp -a "$rel/apps/web" "$WEBROOT/releases/$STUDIO_VERSION.tmp"
  sud rm -rf "$WEBROOT/releases/$STUDIO_VERSION"
  sud mv "$WEBROOT/releases/$STUDIO_VERSION.tmp" "$WEBROOT/releases/$STUDIO_VERSION"
  sud ln -sfn "$WEBROOT/releases/$STUDIO_VERSION" "$WEBROOT/current"
}

pm2_start() {
  NYANG_BASE="$BASE" NYANG_AGENT_MODE="$(grep '^NYANG_AGENT_MODE=' "$BASE/config/env" | cut -d= -f2)" \
    pm2 startOrReload "$BASE/current/deploy/lite/ecosystem.config.js" --update-env
  local i ok=0
  for i in 1 2 3 4 5 6 7 8 9 10; do
    if local_curl -fo /dev/null "http://127.0.0.1:$API_PORT/api/v1/health"; then ok=1; break; fi
    sleep 1
  done
  if [ "$ok" = 1 ]; then echo "  작업실 API 응답 OK (127.0.0.1:$API_PORT)"; else warn "API가 아직 응답하지 않아요: pm2 logs nyang-studio"; fi
  if ask "재부팅 후에도 켜지게 지금 PM2 목록을 저장할까요? (pm2 save — 지금 켜진 앱 목록 그대로 저장)"; then pm2 save; fi
}

agent_port() { if grep -q '^NYANG_AGENT_MODE=separate' "$BASE/config/env"; then echo "$AGENT_PORT"; else echo "$API_PORT"; fi; }

write_snippet() {   # (re)write the Studio's own nginx files; never the site file
  local tmp; tmp=$(mktemp)
  python3 "$BASE/current/deploy/lite/nginx_attach.py" render "$BASE/current/deploy/lite/nginx-locations.conf.template" "$tmp" \
    "$PATH_BASE" "$WEBROOT" "$API_PORT" "$(agent_port)"
  sud mkdir -p /etc/nginx/snippets
  sud install -m 644 "$tmp" "$SNIPPET"; rm -f "$tmp"
  sud install -m 644 "$BASE/current/deploy/lite/nginx-ratelimit.conf" "$RATE"
  sud install -m 644 "$BASE/current/deploy/lite/nginx-proxy.inc" "$PROXY_INC"
}

nginx_test_or_restore() {   # $1 = site file, $2 = its backup
  if sudo nginx -t 2>/tmp/nyang-nginx-test.log; then return 0; fi
  cat /tmp/nyang-nginx-test.log >&2
  sud cp -p "$2" "$1"
  if [ ! -e "$NGX_BACKUP/.had_snippet" ]; then sudo rm -f "$SNIPPET" "$RATE" "$PROXY_INC"; fi
  if sudo nginx -t >/dev/null 2>&1; then die "nginx 검사 실패 → 사이트 파일을 백업으로 되돌렸어요. reload 안 했고 기존 서비스는 그대로예요"
  else die "되돌린 뒤에도 nginx -t가 실패해요. reload하지 않았어요 (지금 서비스는 그대로 돌아요). 로그: /tmp/nyang-nginx-test.log"; fi
}

backup_site() {   # copy kept outside /etc/nginx so nginx never loads it
  mkdir -p "$NGX_BACKUP"; chmod 700 "$NGX_BACKUP"
  local b; b="$NGX_BACKUP/$(basename "$1").$(date -u +%Y%m%dT%H%M%SZ)"
  sudo cp -p "$1" "$b"; sudo chown "$(id -u):$(id -g)" "$b"
  echo "$1" > "$NGX_BACKUP/.site"; echo "$b" > "$NGX_BACKUP/.last"
  echo "$b"
}

backup_now() {
  set -a; . "$BASE/config/env"; set +a
  PYTHONPATH="$BASE/current/services/api" "$BASE/venv/bin/python" -s -m nyang_studio backup
}

# ------------------------------------------------------------------ commands
install() {
  check
  if ours_running; then die "이미 설치돼 있어요. 새 버전은 update를 써요"; fi
  ask "$BASE에 설치하고 PM2 nyang-studio를 127.0.0.1:$API_PORT로 시작할까요? (nginx는 아직 안 건드려요)" || exit 0
  mkdir -p "$BASE"/{config,data,backups,logs,releases}; chmod 700 "$BASE" "$BASE/config" "$BASE/data" "$BASE/backups"
  make_secrets
  write_env
  venv_setup
  place_release
  pm2_start
  say "설치 끝. 아직 바깥에서는 안 보여요."
  echo "다음: cli set-password → cli runner-token → pm2 restart nyang-studio → verify → publish"
}

verify() {
  say "공개 전 검사 (바꾸는 것 없음)"
  local bad=0 c path
  cli doctor || bad=1
  c=$(local_curl -o /dev/null -w '%{http_code}' "http://127.0.0.1:$API_PORT/api/v1/health")
  if [ "$c" = 200 ]; then echo "OK   API 응답"; else echo "막힘 API가 응답하지 않아요 ($c)"; bad=1; fi
  for path in /api/v1/conversations /api/v1/settings /api/v1/runner/commands; do
    c=$(local_curl -o /dev/null -w '%{http_code}' "http://127.0.0.1:$API_PORT$path?workspace=live")
    if [ "$c" = 401 ] || [ "$c" = 403 ]; then echo "OK   로그인·토큰 없이 $path → $c"; else echo "막힘 로그인 없이 $path가 $c을(를) 돌려줘요"; bad=1; fi
  done
  c=$(local_curl -o /dev/null -w '%{http_code}' -X POST "http://127.0.0.1:$(agent_port)/agent/v1/tools/list_tasks")
  if [ "$c" = 401 ] || [ "$c" = 503 ]; then echo "OK   피클 연결: 키 없이 → $c"; else echo "막힘 피클 연결이 키 없이 $c"; bad=1; fi
  c=$(curl -s --noproxy 127.0.0.1 -o /dev/null -w '%{http_code}' -H "Host: evil.example" "http://127.0.0.1:$API_PORT/api/v1/health")
  if [ "$c" = 421 ] || [ "$c" = 400 ]; then echo "OK   낯선 주소(Host) 거부 → $c"; else echo "막힘 낯선 Host가 $c"; bad=1; fi
  if ss -ltnH | awk '{print $4}' | grep -E ":($API_PORT|$AGENT_PORT)\$" | grep -qvE '^(127\.0\.0\.1|\[::1\]):'; then
    echo "막힘 작업실 포트가 127.0.0.1 밖에 열려 있어요"; bad=1
  else echo "OK   작업실 포트는 127.0.0.1에만"; fi
  if [ "$(stat -c %a "$BASE/config/env")" = 600 ]; then echo "OK   설정 파일 600"; else echo "막힘 config/env 권한"; bad=1; fi
  if [ "$bad" = 0 ]; then say "검사 통과 → publish 할 수 있어요"; else die "검사에 막힌 항목이 있어요"; fi
}

publish() {
  verify
  local f; f=$(site_file)
  sudo env NYANG_PUBLIC_PORT="$PUB_PORT" python3 "$ATTACH" check "$f" "$HOST" "$PATH_BASE" || [ "${NYANG_NGINX_FORCE:-0}" = 1 ] || die "사이트 파일을 먼저 확인해 주세요"
  local before_root before_hand; before_root=$(code_of /); before_hand=$(code_of /nyanghand/)
  ask "$f 의 $HOST:$PUB_PORT HTTPS server 블록에 include 한 줄을 넣고 nginx를 reload할까요? (백업 먼저)" || exit 0
  local b; b=$(backup_site "$f"); echo "  백업: $b"
  if [ -e "$SNIPPET" ]; then touch "$NGX_BACKUP/.had_snippet"; else rm -f "$NGX_BACKUP/.had_snippet"; fi
  write_snippet
  local tmp; tmp=$(mktemp)
  sudo env NYANG_PUBLIC_PORT="$PUB_PORT" python3 "$ATTACH" attach "$f" "$HOST" "$SNIPPET" "$tmp"
  sud cp "$tmp" "$f"; rm -f "$tmp"
  echo "  넣은 줄:"; sudo grep -n -A2 "nyang-studio BEGIN" "$f" | sed 's/^/    /'
  nginx_test_or_restore "$f" "$b"
  reload_nginx; sleep 1
  say "바깥 확인 ($ORIGIN)"
  local c bad=0
  c=$(code_of "$PATH_BASE/"); echo "  화면 $PATH_BASE/ → $c"; [ "$c" = 200 ] || bad=1
  c=$(code_of "$PATH_BASE/api/v1/health"); echo "  API health → $c"; [ "$c" = 200 ] || bad=1
  c=$(code_of "$PATH_BASE/api/v1/conversations?workspace=live"); echo "  로그인 없이 대화 목록 → $c (401이 정상)"; [ "$c" = 401 ] || bad=1
  c=$(code_of "$PATH_BASE/api/v1/docs"); echo "  API 문서 → $c (404가 정상)"; [ "$c" = 404 ] || bad=1
  c=$(code_of /); echo "  기존 / → $c (전: $before_root)"; [ "$c" = "$before_root" ] || bad=1
  c=$(code_of /nyanghand/); echo "  기존 /nyanghand/ → $c (전: $before_hand)"; [ "$c" = "$before_hand" ] || bad=1
  if [ "$bad" != 0 ]; then
    warn "확인 결과가 기대와 달라요"
    if ask "방금 넣은 include를 빼고 nginx를 전 상태로 되돌릴까요?"; then nginx_restore "$b"; exit 1; fi
  fi
  say "공개 끝: $ORIGIN$PATH_BASE/   (되돌리기: unpublish 또는 nginx-restore)"
}

unpublish() {
  local f; f=$(site_file)
  if ! sudo grep -q "nyang-studio BEGIN" "$f"; then echo "include가 없어요 (이미 비공개)"; return 0; fi
  ask "$f 에서 작업실 include 줄만 빼고 nginx를 reload할까요?" || exit 0
  local b; b=$(backup_site "$f"); echo "  백업: $b"
  local tmp; tmp=$(mktemp)
  sudo env NYANG_PUBLIC_PORT="$PUB_PORT" python3 "$ATTACH" detach "$f" "$tmp"; sud cp "$tmp" "$f"; rm -f "$tmp"
  touch "$NGX_BACKUP/.had_snippet"   # keep our snippet files if the test fails
  nginx_test_or_restore "$f" "$b"
  reload_nginx
  say "비공개로 바꿨어요. 작업실 프로그램은 127.0.0.1에서 계속 돌아요"
}

nginx_restore() {
  local b="${1:-}"; [ -n "$b" ] || b=$(cat "$NGX_BACKUP/.last" 2>/dev/null || true)
  [ -n "$b" ] && [ -f "$b" ] || die "되돌릴 nginx 백업이 없어요 ($NGX_BACKUP)"
  local f; f=$(cat "$NGX_BACKUP/.site")
  sud cp -p "$b" "$f"
  if sudo nginx -t; then reload_nginx; say "nginx 사이트 파일을 $b 로 되돌렸어요"
  else die "되돌린 파일로도 nginx -t가 실패해요. reload하지 않았어요"; fi
}

update() {
  [ -L "$BASE/current" ] || die "설치돼 있지 않아요 (install 먼저)"
  local cur; cur=$(basename "$(readlink "$BASE/current")")
  [ "$cur" != "$STUDIO_VERSION" ] || [ "${FORCE:-0}" = 1 ] || die "이미 ${STUDIO_VERSION}이에요"
  say "업데이트: $cur → $STUDIO_VERSION"
  local b; b=$(backup_now); echo "  기록 백업: $b"; echo "$b" > "$BASE/.last_update_backup"
  write_env
  venv_setup
  place_release
  if [ -e "$SNIPPET" ]; then
    local snap; snap=$(mktemp); sudo cp -p "$SNIPPET" "$snap"
    write_snippet
    if ! sudo nginx -t 2>/tmp/nyang-nginx-test.log; then
      cat /tmp/nyang-nginx-test.log >&2; sud cp -p "$snap" "$SNIPPET"; die "새 nginx 조각이 검사에 실패해서 전 것으로 되돌렸어요"
    fi
    rm -f "$snap"; reload_nginx
  fi
  pm2_start
  say "업데이트 끝. 문제가 있으면: bash $BASE/current/deploy/lite/nyang-studio.sh rollback"
}

rollback() {
  [ -s "$BASE/.previous" ] || die "되돌릴 이전 버전이 없어요"
  local prev; prev=$(cat "$BASE/.previous"); local v; v=$(basename "$prev")
  ask "코드와 화면을 $v(으)로 되돌릴까요?" || exit 0
  ln -sfn "$prev" "$BASE/current"
  sud ln -sfn "$WEBROOT/releases/$v" "$WEBROOT/current"
  if [ "${1:-}" = "--with-data" ] && [ -s "$BASE/.last_update_backup" ]; then
    local b; b=$(cat "$BASE/.last_update_backup")
    if ask "기록도 업데이트 직전 백업($b)으로 되돌릴까요? 그 뒤의 대화는 사라져요"; then
      pm2 stop nyang-studio >/dev/null
      set -a; . "$BASE/config/env"; set +a
      PYTHONPATH="$prev/services/api" "$BASE/venv/bin/python" -s -m nyang_studio restore "$b"
    fi
  fi
  if [ -e "$SNIPPET" ] && [ -e "$prev/deploy/lite/nginx-locations.conf.template" ]; then
    local snap; snap=$(mktemp); sudo cp -p "$SNIPPET" "$snap"
    write_snippet
    if sudo nginx -t 2>/dev/null; then reload_nginx; else sud cp -p "$snap" "$SNIPPET"; warn "전 버전의 nginx 조각이 검사에 실패해서 지금 것을 그대로 뒀어요"; fi
    rm -f "$snap"
  fi
  pm2_start
  say "되돌림 끝: $v"
}

status() {
  pm2 describe nyang-studio 2>/dev/null | grep -E "status|memory|uptime|restarts" || echo "PM2: 안 켜져 있음"
  [ -L "$BASE/current" ] && echo "버전: $(basename "$(readlink "$BASE/current")")"
  local_curl "http://127.0.0.1:$API_PORT/api/v1/health" && echo
  ps -eo rss=,args= | grep "[n]yang_studio serve" | awk '{printf "메모리: %d MB\n", $1/1024}' || true
  local f; f=$(site_file 2>/dev/null || true)
  if [ -n "$f" ] && sudo grep -q "nyang-studio BEGIN" "$f"; then echo "공개: $ORIGIN$PATH_BASE/"; else echo "공개: 안 됨 (127.0.0.1에서만)"; fi
}

uninstall() {
  ask "작업실을 끌까요? (include 줄·작업실 nginx 파일·PM2 앱만 지우고, 기록·설정 $BASE 은 남겨요)" || exit 0
  unpublish
  sudo rm -f "$SNIPPET" "$RATE" "$PROXY_INC"
  if sudo nginx -t; then reload_nginx; fi
  pm2 delete nyang-studio nyang-studio-agent 2>/dev/null || true
  if ask "PM2 목록도 저장할까요? (pm2 save)"; then pm2 save; fi
  echo "꺼졌어요. 완전히 지우려면 master_key 백업을 확인한 뒤 $BASE 와 $WEBROOT 를 직접 지워 주세요"
}

cli() {
  set -a; . "$BASE/config/env"; set +a
  PYTHONPATH="$BASE/current/services/api" "$BASE/venv/bin/python" -s -m nyang_studio "$@"
}

case "${1:-check}" in
  check) check ;;
  install) install ;;
  verify) verify ;;
  publish) publish ;;
  unpublish) unpublish ;;
  nginx-restore) shift; nginx_restore "${1:-}" ;;
  update) update ;;
  rollback) shift; rollback "$@" ;;
  status) status ;;
  backup) backup_now ;;
  uninstall) uninstall ;;
  cli) shift; cli "$@" ;;
  *) sed -n '2,14p' "$0"; exit 2 ;;
esac
