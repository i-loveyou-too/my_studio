#!/bin/bash
# DB 백업 (AI 호출 없음). 손으로 실행하거나, 원하면 경림님이 직접 cron에 넣어요.
#   bash deploy/server/backup.sh            → deploy/server/backups/nyang-YYYYmmdd-HHMMSS.dump (최근 14개 보관)
set -euo pipefail
cd "$(dirname "$0")"
# 설정·비밀·백업은 코드 폴더 밖에 둬요. 새 버전을 풀어도 그대로 남아요.
export NYANG_CONFIG_DIR="${NYANG_CONFIG_DIR:-$HOME/nyang-studio-config}"
umask 077
B="$NYANG_CONFIG_DIR/backups"
mkdir -p "$B"
f="$B/nyang-$(date +%Y%m%d-%H%M%S).dump"
docker compose -p nyang-studio -f docker-compose.yml --env-file "$NYANG_CONFIG_DIR/.env" exec -T db pg_dump -U nyang_studio -d nyang_studio --format=custom > "$f"
[ -s "$f" ] || { echo "백업이 비어 있어요" >&2; rm -f "$f"; exit 1; }
ls -1t "$B"/nyang-*.dump | tail -n +15 | xargs -r rm -f
echo "백업: $f"
