#!/bin/bash
# 냥's 작업실 자동 실행 끄기. 기록(~/.nyang-studio)은 지우지 않아요.
set -uo pipefail
UID_NUM="$(id -u)"
for name in server runner agentlink; do
  launchctl bootout "gui/$UID_NUM/com.nyangstudio.$name" 2>/dev/null && echo "꺼짐: $name"
  rm -f "$HOME/Library/LaunchAgents/com.nyangstudio.$name.plist"
done
echo "끝. 기록은 ~/.nyang-studio 에 그대로 있어요."
