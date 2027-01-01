# 냥's 작업실 — 경림님이 직접 할 일 (v0.4.3, 2026-12-29 · https://aimon.teamzsoft.com:4433/nyangstudio/)

표시
- 🟢 한도 0 · 바꾸는 것 없음
- 🟡 서버나 Mac에 설치·설정 (경림님 결정)
- 🔴 바깥 공개·계정 (경림님만)
- 💬 AI 한도를 씀 (경림님이 직접 보낸 일만)

**실제 배포(S절)는 경림님 승인 후에만 해요.** 어느 단계도 테스트용 프롬프트를 보내지 않고, 예약 작업(cron)이나 자동 AI 호출을 만들지 않아요.
Docker는 쓰지 않아요 (예전 Docker 방식은 `docs/USER_STEPS_DOCKER.md`).

## 구조
```
휴대폰·PC ──HTTPS:4433──▶ nginx: 기존 aimon.teamzsoft.com:4433 server 블록 (인증서·listen 그대로)
                     ├─ /, /nyanghand/, /omok/ …  ▶ 기존 서비스 (안 건드림)
                     └─ include 한 줄 → /etc/nginx/snippets/nyang-studio.conf
                          ├─ /nyangstudio/              ▶ 화면 정적 파일 (/var/www/nyang-studio/current)
                          ├─ /nyangstudio/api/          ▶ 127.0.0.1:8787  ┐ PM2 앱 1개 nyang-studio
                          └─ /nyangstudio/agent/, /mcp  ▶ 127.0.0.1:8787  ┘ 약 70MB · SQLite
Mac Runner ──HTTPS(밖으로만)──▶ https://aimon.teamzsoft.com:4433/nyangstudio/api/v1/runner
피클 ──HTTPS──▶ /nyangstudio/agent/, /nyangstudio/mcp (경림님이 피클에게 시킬 때만, 터널 없음)
작업실 ──HTTPS──▶ Crosswalk (Muse·요밍, 경림님이 누를 때만)
```
- 공개 포트는 `config/env`의 `NYANG_PUBLIC_PORT`(지금 4433)예요. 이 값으로 nginx server 블록을 고르고, 로그인 요청은 `https://aimon.teamzsoft.com:4433`에서 온 것만 받아요.
- `config/env`에 직접 넣은 다른 값(예: `NYANG_ALLOWED_ORIGINS`)은 update 때 지우지 않고 그대로 둬요 (바꾸기 전 파일은 `config/env.bak`).
- nginx가 `/nyangstudio`를 떼고 127.0.0.1:8787로 넘겨요. `/nyangstudio` → `/nyangstudio/` 로 넘겨 줘요.
- 로그인 쿠키는 `Path=/nyangstudio/api/v1`, `Secure`, `HttpOnly`, `SameSite=Strict`라서 /nyanghand나 AIMON 요청에는 실려 가지 않아요.
- 작업실 경로는 모두 `^~`로 잡아서, 기존 사이트의 이미지·js 캐시 같은 정규식 location이 가로채지 않아요.

### 기존 서비스와 겹치지 않게 지키는 것
| 무엇 | 작업실이 하는 것 | 기존 서비스 |
|---|---|---|
| 사이트 파일 | aimon HTTPS server 블록 끝에 `# nyang-studio BEGIN … END` 세 줄(include 한 줄)만 넣고 뺌. 넣기 전에 백업 | 다른 줄은 한 글자도 안 바뀜 (빼면 원래 파일과 똑같아지는 것 확인) |
| nginx 새 파일 | `snippets/nyang-studio.conf`, `conf.d/nyang-studio-ratelimit.conf`(이름이 nyang_studio_*인 횟수 제한만), `nyang-studio-proxy.inc` | 인증서·HSTS·listen은 기존 것 그대로, 새 인증서 안 받음 |
| reload | `nginx -t` 통과할 때만 무중단 reload. 실패하면 백업으로 되돌리고 reload 안 함 | 냥핸드·AIMON·오목 계속 돎 |
| 폴더 | `/home/clover/nyang-studio`, `/var/www/nyang-studio` | `/home/clover/nyanghand` 등 안 건드림 |
| 포트 | 8787, 127.0.0.1에만 | 3001·3007·3010·3012·8000·8010~8012 안 씀 |
| PM2 | `nyang-studio`만. `pm2 save`는 물어본 뒤에만 | 다른 앱 안 건드림 |

### 메모리
- 실측 66~68MB (API+피클 연결 한 프로세스, SQLite). PM2가 200MB를 넘으면 다시 켜요.
- 지금 swap이 512MB 중 483MB 차 있어서, S-1에서 메모리를 무엇이 쓰는지 먼저 보는 걸 권해요.

### 같은 주소를 쓰는 것에 대해 (한 가지 알아 두실 것)
작업실이 AIMON·냥핸드와 같은 주소(origin)를 쓰면, 쿠키는 경로로 나뉘지만 브라우저 입장에서는 같은 사이트예요.
그래서 만약 AIMON이나 냥핸드 화면에 스크립트를 몰래 넣는 취약점(XSS)이 생기면, 로그인해 둔 브라우저에서 작업실 API도 부를 수 있어요.
모델 호출은 화면에서 직접 누른 동작만 표를 받고 분당 20번으로 막혀 있지만, 더 단단히 하려면 나중에 `studio.teamzsoft.com` 같은 별도 주소로 옮기면 돼요(코드는 그대로, 경로만 바꿈).

---

## S. 냥핸드 서버 (승인 후)
아래에서 `S`는 `S=/home/clover/nyang-studio/current/deploy/lite/nyang-studio.sh` 를 뜻해요 (S-3 설치 후부터).

### S-1. 메모리 먼저 보기 🟢
```bash
free -m
ps -eo rss,comm --sort=-rss | head -8 | awk '{printf "%6d MB  %s\n", $1/1024, $2}'
```

### S-2. 파일 올리기 🟡
```bash
# Mac에서
scp ~/Downloads/nyang-studio-v0.4.3.zip clover@<서버>:~/
# 서버에서
cd ~ && unzip -q nyang-studio-v0.4.3.zip -d nyang-studio-src && cd ~/nyang-studio-src/nyang-studio-v0.4.3
```

### S-3. 점검 🟢 (아무것도 바꾸지 않음)
```bash
NYANG_PUBLIC_PORT=4433 bash deploy/lite/nyang-studio.sh check
```
처음 한 번만 `NYANG_PUBLIC_PORT=4433`을 붙이면 install이 `config/env`에 적어 두고, 그 뒤 명령은 거기서 읽어요.
aimon server 블록이 든 파일을 찾고, `/nyangstudio` 경로가 비어 있는지, 기존 location 목록, 기존 인증서, 포트·메모리·swap을 보여 줘요. 겹치는 게 있으면 여기서 멈춰요.

### S-4. 설치 🟡 (아직 바깥에서 안 보임)
```bash
NYANG_PUBLIC_PORT=4433 bash deploy/lite/nyang-studio.sh install
```
폴더(700)·암호화 키(600)·설정 → venv(FastAPI·uvicorn·cryptography) → 코드와 화면 복사 → PM2 `nyang-studio` 시작(127.0.0.1:8787).
nginx는 이 단계에서 건드리지 않아요. `pm2 save`(재부팅 후 자동 켜짐)는 물어본 뒤에만 해요.
**`/home/clover/nyang-studio/config/master_key`는 따로 안전한 곳에 백업해 주세요.**

### S-5. 비밀번호·Runner 토큰 🟢
```bash
S=/home/clover/nyang-studio/current/deploy/lite/nyang-studio.sh
bash $S cli set-password            # 10자 이상, 화면에 안 보여요
bash $S cli runner-token            # 한 번만 보여요 → M-3에 넣기
pm2 restart nyang-studio
```

### S-6. 공개 전 검사 🟢 (바꾸는 것 없음)
```bash
bash $S verify
```
비밀번호가 없거나, 로그인 없이 대화·설정·Runner 명령이 열리거나, 피클 연결이 키 없이 열리거나, 낯선 주소(Host)를 받거나, 포트가 127.0.0.1 밖에 열려 있으면 "막힘"으로 멈춰요.

### S-7. 공개 🔴 (aimon server 블록에 include 한 줄)
```bash
bash $S publish
```
1. verify를 다시 돌리고, 통과해야 다음으로 가요.
2. 사이트 파일을 `/home/clover/nyang-studio/backups/nginx/`에 백업 (nginx가 읽지 않는 곳).
3. 작업실 nginx 파일 3개를 쓰고, server 블록 끝에 세 줄을 넣고, 넣은 줄을 보여 줘요.
4. `nginx -t` → 통과하면 무중단 reload, 실패하면 백업으로 되돌리고 멈춤.
5. 바깥 확인: `/nyangstudio/` 200, API 200, 로그인 없이 대화 목록 401, API 문서 404, 그리고 기존 `/`와 `/nyanghand/`가 공개 전과 같은 응답인지. 다르면 되돌릴지 물어봐요.

### S-8. 접속 🟢
- 휴대폰·PC에서 `https://aimon.teamzsoft.com:4433/nyangstudio/` → 비밀번호로 로그인.
- 또는 `bash $S cli pair`가 주는 `https://aimon.teamzsoft.com:4433/nyangstudio/#pair=<코드>`(10분, 한 번).
- 로그인 시도는 IP당 1분에 5번(nginx), 10분에 5번(작업실)으로 막혀 있어요. 모든 기기 끊기: `bash $S cli logout-all`.

### S-9. Crosswalk 키 🟢
화면 설정 → Crosswalk 키 저장 (서버에 암호화). 또는 `bash $S cli set-secret crosswalk_key`.

### S-10. 백업 🟢
`bash $S backup` (SQLite 복사본, AI 안 씀). 업데이트 전에는 자동으로 해요. 정기 백업을 원하시면 직접 crontab에 이 한 줄을 넣으면 돼요. 저는 만들지 않아요.

### S-11. 업데이트 🟡 (중복 설치 없음)
새 ZIP을 S-2처럼 풀고 그 폴더에서 `bash deploy/lite/nyang-studio.sh update`
(0.4.0에서 처음 올릴 때만 `NYANG_PUBLIC_PORT=4433 bash deploy/lite/nyang-studio.sh update` — 그러면 포트가 config/env에 적혀요.)
→ 기록 백업 → `releases/<새 버전>` → `current` 바꿔 끼우기 → 화면 교체 → 작업실 nginx 조각 다시 쓰기(`nginx -t` 실패면 전 것 유지) → PM2 reload.

### S-12. 되돌리기 🟡
| 상황 | 명령 |
|---|---|
| 새 버전이 이상해요 | `bash $S rollback` (코드·화면만 바로 전 버전) |
| 기록까지 업데이트 직전으로 | `bash $S rollback --with-data` (한 번 더 물어봐요, 그 뒤 대화는 사라짐) |
| 바깥에서 잠깐 안 보이게 | `bash $S unpublish` (세 줄만 빼고 reload, 프로그램은 켜 둠) |
| nginx 사이트 파일을 공개 직전 그대로 | `bash $S nginx-restore` (마지막 백업), 또는 `bash $S nginx-restore <백업 파일>` |
| 다 끄기 | `bash $S uninstall` (세 줄·작업실 nginx 파일·PM2 앱만 지움, 기록·설정은 남김) |

### S-13. 상태 🟢
`bash $S status` → PM2 상태, 버전, 메모리, 공개 여부.

---

## M. Mac (Runner만)

### M-1. 기존 폴더 업데이트 🟡 (`~/Documents/nyang-studio`, 덮어쓰기 전 백업)
```bash
cd ~/Downloads && unzip -q nyang-studio-v0.4.3.zip          # → ~/Downloads/nyang-studio-v0.4.3
cp -a ~/Documents/nyang-studio ~/Documents/nyang-studio-backup-20261229
rsync -a --delete --exclude '.venv' --exclude 'services/api/.venv' --exclude 'runner/probe/evidence' \
  ~/Downloads/nyang-studio-v0.4.3/ ~/Documents/nyang-studio/
```
- 제외한 것(가상환경, 지난번 Mac 점검 결과)은 그대로 남고, 나머지는 새 버전과 똑같아져요.
- Mac에서는 이제 서버를 안 돌려요. 예전에 Mac 자동 실행을 설치했다면 먼저 끄기: `bash ~/Documents/nyang-studio/deploy/macos/uninstall_launch_agents.sh` (기록은 남음)

### M-2. Python 🟢
Runner는 표준 라이브러리만 써요. `/opt/homebrew/bin/python3.12 --version`

### M-3. Runner 토큰 넣기 🟢 (S-5에서 받은 값)
```bash
mkdir -p ~/.nyang-studio && chmod 700 ~/.nyang-studio
printf '%s' '<S-5에서 받은 토큰>' > ~/.nyang-studio/runner-token && chmod 600 ~/.nyang-studio/runner-token
```

### M-4. 직접 한 번 켜 보기 🟢 (무료 읽기만: Codex 스레드·한도, agy usage, claude agents)
```bash
cd ~/Documents/nyang-studio/runner
/opt/homebrew/bin/python3.12 -s -m nyang_runner --server https://aimon.teamzsoft.com:4433/nyangstudio --chat --notify --roots ~/Documents
```
- Runner는 서버로 나가는 HTTPS만 써요. Mac에 열리는 포트는 없어요. `http://` 주소는 거부해요.
- `--roots`: 서버가 보내는 작업 폴더를 이 폴더 안으로만 허용해요.
- 화면 설정의 "Runner 마지막 연결"에 시각이 뜨면 연결된 거예요.
- 💬 첫 확인은 화면에서 모델 호출을 켜고 **실제로 시킬 일**을 보내는 것으로 해요.
- 선택 🟡: Claude Code 대화 가져오기를 허용하려면 `--allow-claude-transcripts` 추가.

### M-5. 로그인할 때 자동 실행 🟡 (`~/Library/LaunchAgents`에 Runner 설정 1개)
```bash
cd ~/Documents/nyang-studio
PYTHON=/opt/homebrew/bin/python3.12 bash deploy/macos/install_launch_agents.sh --runner-only \
  --server https://aimon.teamzsoft.com:4433/nyangstudio --chat --notify --roots "~/Documents"
```
Runner가 켜지는 것뿐이고 모델은 부르지 않아요. 끄기: `bash deploy/macos/uninstall_launch_agents.sh`

---

## C. Crosswalk (Muse · 요밍 (dots)) — 연결은 완료하셨어요
1. 🟢 S-9에서 키 넣기.
2. 🟢 화면에서 친구별 대상 저장: 도라미·햄토리 → 받는 이름 `Muse`, 여우 → 받는 이름 `요밍 (dots)`. board(비공개 crosswalk) 이름은 선택이에요.
   - 받는 이름만 있으면 메시지는 1:1(`to`)로 가고, 답은 inbox에서 읽어요.
   - 업무 배정과 상태 확인은 board 이름이 있어야 돼요. 요밍(dots)은 비공개 board를 권해요 (다른 글에 깨지 않게).
3. 🟢 "상태 확인"을 누르면 board 멤버 정보를 한 번 읽어 와요(AI 없음). 친구 카드에 연결 상태와 마지막 활동 시각이 보여요.
4. 💬 메시지 보내기·업무 배정은 누를 때만. 업무 배정에서 "깨우기"를 끄면 상대가 다음에 확인할 때 가져가요.
5. 🟢 결과는 "답장 확인"을 누를 때 가져와요(새 글·업무 목록 읽기, AI 없음).
6. 하지 않는 것: dot 예약 작업, Crosswalk wake 규칙 설정. **학생 정보는 보내지 않아요.**

## P. 피클 (모몽가) — 기존 HTTPS 주소 그대로, 터널 없음, Crosswalk 없이도 돼요
1. 🟢 화면 설정 → 에이전트 연결 켜기 (기본 꺼짐, 꺼져 있으면 503).
2. 🟢 모몽가 키 만들기: 화면 설정, 또는 `bash $S cli agent-token create --friend 모몽가` (한 번만 보임, 30일 만료).
3. 🔴 피클에서: 키를 My Pickle → Secrets(보안 카드)에 저장 → "냥's 작업실 연결해 줘. 안내 `https://aimon.teamzsoft.com:4433/nyangstudio/agent/v1/guide`, 도구 `https://aimon.teamzsoft.com:4433/nyangstudio/agent/v1/tools/<도구>`, 키는 비밀값으로 Authorization: Bearer에. 내가 확인해 달라고 할 때만 불러 줘." (MCP 주소: `https://aimon.teamzsoft.com:4433/nyangstudio/mcp`)
4. 💬 모몽가 대화는 Crosswalk 대상 없이 열려요. 메시지를 보내거나 "피클에게 맡기기"를 누르면 맡길 일로 올라가요 → 피클 앱에서 "냥's 작업실 확인해 줘". 바깥에서 피클을 바로 깨우는 방법은 없고, 피클 예약 작업도 만들지 않아요.
5. 🟢 끄기: 설정에서 끄거나 `bash $S cli agent-token revoke <ref>`.

## D. 한도를 쓰는 곳 (이것뿐)
| 언제 | 누구 한도 |
|---|---|
| 친구에게 메시지·추가 지시·승인·회의·인수인계 보내기를 **누를 때** | Codex·Claude·Antigravity |
| Crosswalk로 보내기, 또는 "깨우기" 켠 업무 배정을 **누를 때** | Muse·요밍 |
| 경림님이 피클에게 "냥's 작업실 확인해 줘"라고 할 때 | 피클 |

한도를 안 쓰는 것: 상태·한도 조회, 캐릭터 움직임, 친구 카드, 상태 확인, 답장 확인, 가져오기, 알림, 백업, 작업 공간, 중단, 자동 실행, Runner 연결, 배포 스크립트 전부.
