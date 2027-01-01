#!/bin/bash
# 백업에서 되돌리기 (현재 DB 내용을 그 백업으로 바꿔요). 먼저 지금 상태를 백업해 둬요.
#   bash deploy/server/restore.sh backups/nyang-20261229-120000.dump
set -euo pipefail
cd "$(dirname "$0")"
# 설정·비밀·백업은 코드 폴더 밖에 둬요. 새 버전을 풀어도 그대로 남아요.
export NYANG_CONFIG_DIR="${NYANG_CONFIG_DIR:-$HOME/nyang-studio-config}"
[ -f "${1:-}" ] || { echo "백업 파일을 지정해 주세요" >&2; exit 2; }
DC="docker compose -p nyang-studio -f docker-compose.yml --env-file $NYANG_CONFIG_DIR/.env"
bash ./backup.sh
$DC stop api agentlink
$DC exec -T db pg_restore -U nyang_studio -d nyang_studio --clean --if-exists --no-owner < "$1"
$DC start api agentlink
echo "되돌렸어요: $1"
