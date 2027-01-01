#!/bin/bash
# 냥's 작업실 서버 첫 설치 / 업데이트 (냥핸드 서버에서, 경림님 승인 후에만 실행)
#   bash deploy/server/setup.sh check     설치 전 점검만 (아무것도 바꾸지 않음)
#   bash deploy/server/setup.sh install   비밀 파일 만들기 → 이미지 빌드 → 컨테이너 시작
#   bash deploy/server/setup.sh update    새 코드로 다시 빌드·재시작 (DB·비밀값 그대로)
# AI를 부르는 단계는 없어요. 예약 작업도 만들지 않아요.
set -euo pipefail
cd "$(dirname "$0")"
# 설정·비밀·백업은 코드 폴더 밖에 둬요. 새 버전을 풀어도 그대로 남아요.
export NYANG_CONFIG_DIR="${NYANG_CONFIG_DIR:-$HOME/nyang-studio-config}"
DC="docker compose -p nyang-studio -f docker-compose.yml --env-file $NYANG_CONFIG_DIR/.env"
APP_UID=10001

need() { command -v "$1" >/dev/null || { echo "없음: $1" >&2; exit 1; }; }

port_free() {
  if command -v ss >/dev/null && ss -ltn "sport = :$1" | grep -q LISTEN; then
    if $DC ps --format '{{.Name}}' 2>/dev/null | grep -q .; then return 0; fi  # our own stack
    echo "포트 $1을(를) 이미 누가 쓰고 있어요 (.env에서 NYANG_API_PORT/NYANG_AGENT_PORT를 바꿔 주세요)" >&2; return 1
  fi
}

check() {
  need docker
  docker compose version >/dev/null || { echo "docker compose v2가 필요해요" >&2; exit 1; }
  mkdir -p "$NYANG_CONFIG_DIR" && chmod 700 "$NYANG_CONFIG_DIR"
  [ -f "$NYANG_CONFIG_DIR/.env" ] || { cp .env.example "$NYANG_CONFIG_DIR/.env"; chmod 600 "$NYANG_CONFIG_DIR/.env"
    echo "$NYANG_CONFIG_DIR/.env를 만들었어요. NYANG_PUBLIC_HOST를 실제 주소로 고친 뒤 다시 실행해 주세요" >&2; exit 1; }
  set -a; . "$NYANG_CONFIG_DIR/.env"; set +a
  [ "${NYANG_PUBLIC_HOST:-studio.example.com}" != "studio.example.com" ] || { echo ".env의 NYANG_PUBLIC_HOST를 실제 주소로 바꿔 주세요" >&2; exit 1; }
  port_free "${NYANG_API_PORT:-8787}"; port_free "${NYANG_AGENT_PORT:-8788}"
  if docker ps --format '{{.Names}}' | grep -v '^nyang-studio-' | grep -qi 'nyang-studio'; then
    echo "이름이 비슷한 다른 컨테이너가 있어요. 확인해 주세요" >&2
  fi
  [ -d ../../apps/web ] || { echo "apps/web(화면)이 없어요. 통합 ZIP을 풀었는지 확인해 주세요" >&2; exit 1; }
  echo "점검 OK: 프로젝트 이름 nyang-studio, 주소 $NYANG_PUBLIC_HOST, 포트 127.0.0.1:${NYANG_API_PORT:-8787}/${NYANG_AGENT_PORT:-8788}"
}

secrets_files() {
  umask 077
  local S="$NYANG_CONFIG_DIR/secrets"
  mkdir -p "$S" "$NYANG_CONFIG_DIR/backups"
  [ -s "$S/master_key" ] || head -c 32 /dev/urandom | base64 | tr '+/' '-_' > "$S/master_key"
  [ -s "$S/pg_password" ] || head -c 32 /dev/urandom | base64 | tr -d '+/=' > "$S/pg_password"
  # the app runs as uid $APP_UID inside the container: let only that group read the two files
  local SUDO=""; [ "$(id -u)" = 0 ] || SUDO="sudo"
  $SUDO chown root:$APP_UID "$S/master_key" "$S/pg_password" && $SUDO chmod 640 "$S/master_key" "$S/pg_password" && $SUDO chmod 750 "$S"
  echo "비밀 파일: $S (master_key를 잃으면 저장된 키를 풀 수 없어요. 서버 밖 안전한 곳에도 한 부 보관해 주세요)"
}

case "${1:-check}" in
  check) check ;;
  install)
    check; secrets_files
    $DC build
    $DC up -d
    echo "다음: 비밀번호와 Runner 토큰을 정해 주세요"
    echo "  $DC exec api python -s -m nyang_studio set-password"
    echo "  $DC exec api python -s -m nyang_studio runner-token"
    echo "  $DC restart api agentlink"
    ;;
  update)
    check
    bash ./backup.sh
    $DC build
    $DC up -d
    $DC ps
    ;;
  *) echo "check | install | update" >&2; exit 2 ;;
esac
