# (대안) Docker로 올리기 — v0.3.0 방식. 냥핸드 서버는 Docker가 없어서 USER_STEPS.md(경량)를 써요

표시
- 🟢 한도 0 · 바꾸는 것 없음
- 🟡 서버나 Mac에 설치·설정 (경림님 결정)
- 🔴 계정·인증서·DNS·바깥 공개 (경림님만)
- 💬 AI 한도를 씀 (경림님이 직접 보낸 일만)

**실제 배포(S절)는 경림님 승인 후에만 진행해요.** 어느 단계도 테스트용 프롬프트를 보내지 않고, 예약 작업을 만들지 않아요.

## 구조
```
휴대폰·PC 브라우저 ──HTTPS──▶ 냥핸드 서버의 기존 리버스 프록시 (studio.<도메인>)
                                 ├─ /            ▶ 127.0.0.1:8787  api (화면 + FastAPI)
                                 └─ /agent, /mcp ▶ 127.0.0.1:8788  agentlink (피클)
                                   api·agentlink ─(내부망)─▶ PostgreSQL 16 (nyang-studio 전용)
                                   api ──HTTPS──▶ Crosswalk (경림님이 누를 때만)
Mac Runner ──HTTPS(밖으로만)──▶ api : 명령 받기 → Codex·Claude Code·Antigravity 실행 → 결과 올리기
피클 ──HTTPS──▶ /agent, /mcp (경림님이 피클에게 시킬 때만)
```
냥핸드와 이름·네트워크·볼륨·DB·포트가 모두 따로예요. 냥핸드 쪽 변경은 프록시에 `server` 블록 하나 추가하는 것뿐이에요.

서버 명령 줄이기: 아래 `DC`는 이 줄을 뜻해요.
```bash
DC="docker compose -p nyang-studio -f deploy/server/docker-compose.yml --env-file $HOME/nyang-studio-config/.env"
```

---

## S. 냥핸드 서버 (승인 후)

### S-0. 먼저 알려 주실 것
서버 OS, Docker·docker compose 여부, 쓰고 있는 리버스 프록시(nginx·Caddy·Traefik 등), 작업실에 쓸 주소(예: `studio.<도메인>`), 인증서 방식, 냥핸드가 쓰는 포트. 이걸 보고 S-4 프록시 설정을 맞춰요.

### S-1. 파일 올리기 🟡
```bash
# Mac에서
scp ~/Downloads/nyang-studio-v0.3.0.zip <서버>:~/
# 서버에서
mkdir -p ~/nyang-studio-releases && cd ~/nyang-studio-releases && unzip -q ~/nyang-studio-v0.3.0.zip
cd nyang-studio-v0.3.0
```

### S-2. 점검 🟢 (아무것도 바꾸지 않음)
```bash
bash deploy/server/setup.sh check
```
처음이면 `~/nyang-studio-config/.env`를 만들고 멈춰요. `NYANG_PUBLIC_HOST`를 실제 주소로 고치고, 냥핸드와 포트가 겹치면 `NYANG_API_PORT`·`NYANG_AGENT_PORT`도 바꾼 뒤 다시 실행해요.

### S-3. 설치 🟡 (비밀 파일 만들기 → 이미지 빌드 → 컨테이너 시작)
```bash
bash deploy/server/setup.sh install
$DC exec api python -s -m nyang_studio set-password      # 로그인 비밀번호 (10자 이상, 화면에 안 보임)
$DC exec api python -s -m nyang_studio runner-token      # Mac Runner 토큰 (한 번만 보임 → M-3)
$DC restart api agentlink
```
`~/nyang-studio-config/secrets/master_key`는 **서버 밖 안전한 곳에도 한 부** 보관해요. 잃으면 저장된 Crosswalk 키를 풀 수 없어요(다시 넣으면 됨).

### S-4. HTTPS 주소 연결 🔴 (기존 프록시에 블록 하나 추가)
- nginx: `deploy/server/proxy/nginx-nyang-studio.conf`를 주소·인증서 경로·포트만 바꿔 넣고 `sudo nginx -t && sudo systemctl reload nginx`
- Caddy: `deploy/server/proxy/Caddyfile.snippet`을 Caddyfile에 추가하고 reload
- 인증서·DNS: 그 주소를 서버로 연결하고, 냥핸드에 쓰는 방식 그대로(certbot 등)

### S-5. 접속 확인 🟢
휴대폰에서 `https://<주소>` → 비밀번호로 로그인. 화면에 비밀번호 칸이 아직 없으면 연결 코드로:
```bash
$DC exec api python -s -m nyang_studio pair       # 8자 코드, 10분 동안 한 번
```
모든 기기 로그아웃: `$DC exec api python -s -m nyang_studio logout-all`

### S-6. Crosswalk 키 넣기 🟢 (서버에 암호화 저장)
화면 설정 → Crosswalk 키, 또는 `$DC exec api python -s -m nyang_studio set-secret crosswalk_key` 후 `$DC restart api`.
Mac의 `~/.nyang-studio/crosswalk-key` 파일은 이제 안 써요(지워도 돼요).

### S-7. 백업 🟢
```bash
bash deploy/server/backup.sh                                          # ~/nyang-studio-config/backups/ (최근 14개)
bash deploy/server/restore.sh ~/nyang-studio-config/backups/<파일>.dump  # 되돌리기 (먼저 지금 상태를 백업해요)
```
매일 자동 백업을 원하시면 경림님이 직접 cron에 넣어요(DB 복사만, AI 없음):
`30 4 * * * bash $HOME/nyang-studio-releases/nyang-studio-v0.3.0/deploy/server/backup.sh`

### S-8. 다음 버전으로 업데이트 🟡 (중복 설치 없음)
```bash
cd ~/nyang-studio-releases && unzip -q ~/nyang-studio-v<새버전>.zip && cd nyang-studio-v<새버전>
bash deploy/server/setup.sh update      # 백업 → 새 이미지 빌드 → 같은 이름으로 컨테이너 교체
```
같은 프로젝트 이름(`nyang-studio`)과 같은 설정 폴더를 쓰므로 DB·기록·비밀값·로그인은 그대로이고 컨테이너만 바뀌어요. 이전 릴리스 폴더는 확인 후 지워도 돼요.

---

## M. Mac (Runner만)

### M-1. 기존 폴더 업데이트 🟡 (`~/Documents/nyang-studio`, 덮어쓰기 전 백업)
```bash
cd ~/Downloads && unzip -q nyang-studio-v0.3.0.zip          # → ~/Downloads/nyang-studio-v0.3.0
cp -a ~/Documents/nyang-studio ~/Documents/nyang-studio-backup-20261229
rsync -a --delete --exclude '.venv' --exclude 'services/api/.venv' --exclude 'runner/probe/evidence' \
  ~/Downloads/nyang-studio-v0.3.0/ ~/Documents/nyang-studio/
```
- 제외한 것(가상환경, 지난번 Mac 점검 결과)은 그대로 남고, 나머지는 새 버전과 똑같아져요. 옛 파일이 섞이지 않아요.
- Mac에서는 이제 서버를 안 돌려요. 예전 `services/api/.venv`(Python 3.9로 만든 것)는 안 쓰니 지워도 돼요: `rm -rf ~/Documents/nyang-studio/services/api/.venv`
- 예전에 Mac 자동 실행을 설치했다면 먼저 끄기: `bash ~/Documents/nyang-studio/deploy/macos/uninstall_launch_agents.sh` (기록은 남음)

### M-2. Python 🟢
Runner는 표준 라이브러리만 써서 설치할 패키지가 없어요. 확인하신 Homebrew Python 3.12를 써요: `/opt/homebrew/bin/python3.12 --version`

### M-3. Runner 토큰 넣기 🟢 (S-3에서 받은 값)
```bash
mkdir -p ~/.nyang-studio && chmod 700 ~/.nyang-studio
printf '%s' '<S-3에서 받은 토큰>' > ~/.nyang-studio/runner-token && chmod 600 ~/.nyang-studio/runner-token
```

### M-4. 직접 한 번 켜 보기 🟢 (무료 읽기만: Codex 스레드·한도, agy usage, claude agents)
```bash
cd ~/Documents/nyang-studio/runner
/opt/homebrew/bin/python3.12 -s -m nyang_runner --server https://<주소> --chat --notify --roots ~/Documents
```
- `--roots`: 서버가 보내는 작업 폴더를 이 폴더 안으로만 허용해요(여러 개 가능).
- 화면 설정의 "Runner 마지막 연결"에 시각이 뜨면 연결된 거예요.
- 💬 첫 확인은 화면에서 모델 호출을 켜고 **실제로 시킬 일**을 보내는 것으로 해요.
- 선택 🟡: Claude Code 대화 가져오기를 허용하려면 `--allow-claude-transcripts` 추가.

### M-5. 로그인할 때 자동 실행 🟡 (`~/Library/LaunchAgents`에 Runner 설정 1개)
```bash
cd ~/Documents/nyang-studio
PYTHON=/opt/homebrew/bin/python3.12 bash deploy/macos/install_launch_agents.sh --runner-only \
  --server https://<주소> --chat --notify --roots "~/Documents"
```
다시 실행하면 기존 설정을 바꿔 끼워요(중복 없음). 끄기: `bash deploy/macos/uninstall_launch_agents.sh`

---

## C. Crosswalk (Muse · 요밍 (dots)) — 연결은 완료하셨어요
1. 🟢 S-6에서 키 넣기.
2. 🟢 화면에서 친구별 대상 저장: 도라미·햄토리 → board 이름 + 이름 `Muse`, 여우 → board 이름 + 이름 `요밍 (dots)`.
3. 🟢 "상태 확인"을 누르면 board 멤버 정보를 한 번 읽어 와요(AI 없음). 친구 카드에 연결 상태와 마지막 활동 시각이 보여요.
4. 💬 메시지 보내기·업무 배정은 누를 때만. 업무 배정에서 "깨우기"를 끄면 상대가 다음에 확인할 때 가져가요.
5. 🟢 결과는 "답장 확인"을 누를 때 가져와요(새 글·업무 목록 읽기, AI 없음).
6. 하지 않는 것: dot 예약 작업, Crosswalk wake 규칙 설정. **학생 정보는 보내지 않아요.**

## P. 피클 (모몽가) — 서버에 있으니 터널이 필요 없어요
1. 🟢 화면 설정 → 에이전트 연결 켜기 (기본 꺼짐).
2. 🟢 모몽가 키 만들기: 화면 설정, 또는 `$DC exec api python -s -m nyang_studio agent-token create --friend 모몽가` (한 번만 보임, 30일 만료).
3. 🔴 피클에서: 키를 My Pickle → Secrets(보안 카드)에 저장 → "냥's 작업실 연결해 줘. 안내 `https://<주소>/agent/v1/guide`, 도구 `https://<주소>/agent/v1/tools/<도구>`, 키는 비밀값으로 Authorization: Bearer에. 내가 확인해 달라고 할 때만 불러 줘." (MCP 주소: `https://<주소>/mcp`)
4. 💬 작업실에서 "피클에게 맡기기" → 피클 앱에서 "냥's 작업실 확인해 줘". 바깥에서 피클을 바로 깨우는 방법은 없고, 피클 예약 작업도 만들지 않아요.
5. 🟢 끄기: 설정에서 끄거나 `$DC exec api python -s -m nyang_studio agent-token revoke <ref>`.

## D. 한도를 쓰는 곳 (이것뿐)
| 언제 | 누구 한도 |
|---|---|
| 친구에게 메시지·추가 지시·승인·회의·인수인계 보내기를 **누를 때** | Codex·Claude·Antigravity |
| Crosswalk로 보내기, 또는 "깨우기" 켠 업무 배정을 **누를 때** | Muse·요밍 |
| 경림님이 피클에게 "냥's 작업실 확인해 줘"라고 할 때 | 피클 |

한도를 안 쓰는 것: 상태·한도 조회, 캐릭터 움직임, 친구 카드, 상태 확인, 답장 확인, 가져오기, 알림, 백업, 작업 공간, 중단, 자동 실행, Runner 연결.

---
예전 방식(Mac에서 서버까지 돌리기)은 `docs/USER_STEPS_MAC_ONLY.md`에 남겨 두었어요.
