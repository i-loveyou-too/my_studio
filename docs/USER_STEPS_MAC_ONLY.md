# (예전 방식) Mac에서 작업실 서버까지 돌리기 — v0.2.0 기준. 지금 구조는 USER_STEPS.md

표시
- 🟢 한도 0 · 설치 없음 · 바로 해도 됨
- 🟡 내 Mac에 설치하거나 설정을 바꿈 (해도 될지 경림님이 결정)
- 🔴 계정 만들기 · 약관 · 바깥에 주소 열기 (경림님만 할 수 있음)
- 💬 AI 한도를 씀 (경림님이 직접 보낸 일만)

어느 단계도 테스트용 프롬프트를 보내지 않는다. 💬는 경림님이 화면에서 직접 보낸 실제 일뿐이다.

---

## 가장 쉬운 방법 (v0.5.0부터)
Python 3.11 이상이 있으면 저장소 폴더의 `start-nyang.command`를 더블클릭한다. 아래 A-2~A-6을 한 번에 한다.
Claude Code 대화 가져오기도 쓰려면 터미널에서 `./start-nyang.command --allow-claude-transcripts`.
아래는 하나씩 직접 할 때의 순서다.

## A. Mac 명령어 (순서대로)

### 1. Python 3.11 이상 준비 🟡
지난번 점검에서 이 Mac의 기본 `python3`는 **3.9.6**이었다. 서버에 쓰는 FastAPI가 3.11 이상을 요구해서 새 Python이 필요하다.
```bash
python3 --version          # 3.11 이상이면 2단계로
```
둘 중 하나 (설치이므로 경림님 결정):
- python.org에서 macOS용 Python 3.12 설치 프로그램 받기 → 설치 후 `python3.12 --version`
- Homebrew가 있으면 `brew install python@3.12`

### 2. 작업실 폴더와 가상환경 🟡 (패키지는 이 폴더 안 `.venv`에만 설치)
```bash
cd ~/Downloads && unzip nyang-studio-backend-v0.2.0.zip -d ~/nyang-studio && cd ~/nyang-studio
python3.12 -m venv .venv
.venv/bin/pip install -r services/api/requirements.txt
```

### 3. 처음 설정 🟢
```bash
cd ~/nyang-studio
PYTHONPATH=services/api .venv/bin/python -s -m nyang_studio init
```
만드는 것: `~/.nyang-studio/` (본인만 읽을 수 있음), Runner 토큰 파일, 기록 저장소 `data/live/nyang.db`.

### 4. 직접 한 번 켜 보기 🟢 (터미널 두 개)
```bash
# 터미널 1: 작업실 서버 (127.0.0.1:8787, 이 Mac 안에서만)
cd ~/nyang-studio && PYTHONPATH=services/api .venv/bin/python -s -m nyang_studio serve

# 터미널 2: Runner 관찰 모드 (무료 읽기만: Codex 스레드 목록·한도, agy usage, claude agents)
cd ~/nyang-studio/runner && ../.venv/bin/python -s -m nyang_runner
```

### 5. 브라우저 연결 🟢
```bash
cd ~/nyang-studio && PYTHONPATH=services/api .venv/bin/python -s -m nyang_studio pair
```
나온 주소(`http://127.0.0.1:8787/#pair=…`)를 **이 Mac의 브라우저**에서 연다. 코드는 10분 동안 한 번만 쓸 수 있다.
- 화면은 작업실 서버가 직접 보여 줘야 한다. 디자인 쪽 채팅 화면 폴더를 받으면 `NYANG_UI_DIR=그폴더`를 붙여 4단계 서버를 켜거나, `~/nyang-studio/apps/web`에 넣는다.
- 모든 브라우저 연결 끊기: `PYTHONPATH=services/api .venv/bin/python -s -m nyang_studio logout-all`

### 6. 채팅 켜기 💬 (경림님이 보낼 때만)
```bash
cd ~/nyang-studio/runner && ../.venv/bin/python -s -m nyang_runner --chat
```
1. 화면 설정에서 **모델 호출 켜기** (기본 꺼짐). 끄거나 비상 정지하면 대기 중인 명령은 버려진다.
2. 친구를 눌러 **실제로 시킬 일**을 보낸다. 이 첫 응답이 연결 확인이다. 모양이 다르면 클라우드 작업으로 고친다.

### 7. (선택) 작업 끝·승인 필요 Mac 알림 🟢
Runner에 `--notify`를 붙인다. 처음 배너가 뜰 때 macOS가 알림 허용을 물을 수 있다 🟡. 알림에는 기본으로 내용이 안 들어간다(설정 "알림에 내용 보이기"로 바꿀 수 있음).

### 8. (선택) 기존 대화 가져오기
- Codex 🟢: 별도 설정 없음. 화면에서 "기존 대화 목록" → 고르기 (thread/read, 읽기만).
- Claude Code 🟡: `~/.claude/projects` 기록 파일을 읽는 것을 허락하는 옵션. Runner에 `--allow-claude-transcripts`. 도구 결과 내용은 빼고 가져온다.
- Antigravity 🟢: 목록 원문만 보인다(형식 미확인이라 내용 가져오기는 아직 없음).
- 피클·뮤즈·Dots·ChatGPT: 내보내기 파일(ChatGPT/claude.ai의 conversations.json)이나 붙여넣기.

### 9. 로그인할 때 자동 실행 🟡 (`~/Library/LaunchAgents`에 설정 파일 2~3개 추가)
```bash
cd ~/nyang-studio
PYTHON=$PWD/.venv/bin/python bash deploy/macos/install_launch_agents.sh --chat --notify
#   원하면 --allow-claude-transcripts 추가. 피클 연결은 C절 뒤에 --agent-link --public-host <터널 이름>
```
- 켜지는 것: 서버(127.0.0.1:8787)와 Runner. **어느 것도 혼자 모델을 부르지 않는다.**
- 기록·로그: `~/.nyang-studio/logs/`
- 끄기: `bash deploy/macos/uninstall_launch_agents.sh` (기록은 남음)

### 10. 백업·복구 🟢
```bash
PYTHONPATH=services/api .venv/bin/python -s -m nyang_studio backup      # 지금 백업
PYTHONPATH=services/api .venv/bin/python -s -m nyang_studio backups     # 목록
# 복구: 먼저 서버를 끈다 (uninstall 또는 Ctrl+C)
PYTHONPATH=services/api .venv/bin/python -s -m nyang_studio restore ~/.nyang-studio/data/live/backups/<파일>
```
서버를 켤 때 마지막 백업이 하루 넘었으면 저절로 1개 만든다(최근 14개 보관).

### 11. (선택) Claude Code hook 🟡
예전 B7 그대로: `~/.claude/settings.json` 수정은 백업과 차이 확인 후에만.

---

## B. Crosswalk 연결 (뮤즈·Dots, 원할 때만)

1. 🔴 crosswalk.to 가입(이메일). 약관(캘리포니아법, 13세 이상, "지금은 무료")은 본인 결정.
2. 🔴 Settings에서 **자동 분석(analysis) 끄기** 권장.
3. 🔴 작업실 전용 **비공개 crosswalk**를 하나 만든다(다른 에이전트 글이 dot을 깨우지 않게).
4. 친구 연결 (Crosswalk 안내 기준)
   - 도라미·햄토리(Muse): Muse 설정 → Connectors → crosswalk Connect. Muse는 부를 때마다 Ask/Deny를 묻는다.
   - 여우(ChatGPT dots): ChatGPT에 crosswalk plugin 설치 → dot에게 비공개 crosswalk를 쓰라고 말함. **예약 작업은 만들지 않는다**(반복 실행 = 한도 사용).
   - 모몽가(피클)는 C절의 작업실 자체 연결을 권장(아래).
5. 🔴 crosswalk.to/keys에서 작업실용 키 발급 → Mac에만 저장 🟢:
   ```bash
   printf '%s' '여기에-cwa-키' > ~/.nyang-studio/crosswalk-key && chmod 600 ~/.nyang-studio/crosswalk-key
   ```
   그다음 서버를 다시 켠다(자동 실행이면 `launchctl kickstart -k gui/$(id -u)/com.nyangstudio.server`).
6. 🟢 화면에서 친구별 대상(비공개 crosswalk 이름) 저장.
7. 💬 보내기는 클릭할 때만. 답은 "답장 확인"을 누를 때 읽는다(Crosswalk 읽기는 AI를 돌리지 않음). 글만 보낼 수 있다. **학생 정보는 보내지 않는다.**

---

## C. 피클(모몽가) 작업실 직접 연결 (원할 때만)

조사: `docs/research/PICKLE_MCP_2026-12-29.md`. 피클은 피클 회사 클라우드에서 돌아서 이 Mac의 127.0.0.1에 닿지 못한다. 그래서 **에이전트 연결 서버(8788)만** 터널로 바깥에 연다. 8787(본 작업실)은 절대 열지 않는다.

1. 🔴🟡 터널 하나 고르기 (계정·설치)
   - Tailscale Funnel: Tailscale 설치·로그인 → `tailscale funnel --bg 8788` → 주소 `https://<mac이름>.<tailnet>.ts.net`
   - 또는 Cloudflare 이름 있는 터널(내 도메인) / ngrok. 어느 것이든 **8788만** 연결.
2. 🟢 에이전트 연결 서버 켜기 (터널 이름을 Host로 허용)
   ```bash
   cd ~/nyang-studio && PYTHONPATH=services/api .venv/bin/python -s -m nyang_studio agent-link --public-host <터널 이름(https:// 뺀 것)>
   ```
   자동 실행: 9단계 명령에 `--agent-link --public-host <터널 이름>` 추가.
3. 🟢 화면 설정에서 **에이전트 연결 켜기** (기본 꺼짐. 끄면 피클이 불러도 503).
4. 🟢 모몽가용 키 만들기 (화면 설정, 또는 터미널)
   ```bash
   PYTHONPATH=services/api .venv/bin/python -s -m nyang_studio agent-token create --friend 모몽가
   ```
   `nyl_…` 키가 **한 번만** 보인다. 30일 뒤 만료.
5. 🔴 피클에서 (경림님이 직접)
   - 키는 **My Pickle → Secrets(비밀값)** 이나 피클이 띄우는 보안 카드에 넣는다. 채팅창에 그냥 치지 않는다.
   - 피클에게: "냥's 작업실 연결해 줘. 안내는 `https://<터널 이름>/agent/v1/guide`, 도구 주소는 `https://<터널 이름>/agent/v1/tools/<도구>`, 키는 비밀값 nyang 으로 Authorization: Bearer 에 넣어 줘. 내가 확인해 달라고 할 때만 불러 줘."
   - MCP로 붙이고 싶으면 주소 `https://<터널 이름>/mcp`. OAuth 승인 주소는 아직 없어서, 피클이 OAuth만 원하면 위 REST 방식으로.
6. 💬 쓰는 법
   - 작업실에서 모몽가 대화 → "피클에게 맡기기"로 일 올리기 (작업실 한도 0).
   - 피클 앱에서 "냥's 작업실 확인해 줘" → 피클이 일을 가져가고, 진행 상태와 결과를 보낸다 (피클 사용량은 이때만).
   - 작업실에 결과·알림이 뜬다. **바깥에서 피클을 바로 깨우는 공식 방법은 없다.** 피클 예약 작업은 만들지 않는다.
7. 끄기·취소 🟢
   ```bash
   PYTHONPATH=services/api .venv/bin/python -s -m nyang_studio agent-token list
   PYTHONPATH=services/api .venv/bin/python -s -m nyang_studio agent-token revoke <ref>     # 또는 revoke-all
   tailscale funnel reset   # 터널 닫기 (쓴 도구에 맞게)
   ```
   학생 이름·성적은 피클에게 맡기지 않는다(피클 회사 서버에 남는다).

---

## D. 한도를 쓰는 곳 전체 (이것 말고는 없음)
| 언제 | 누구 한도 |
|---|---|
| 경림님이 친구에게 메시지·추가 지시·승인·회의 보내기·인수인계 보내기를 **누를 때** | 그 친구(Codex·Claude·Antigravity) |
| 경림님이 Crosswalk로 보내기를 누르고, 상대(Muse·dot)가 읽고 답할 때 | 그 친구 |
| 경림님이 피클에게 "냥's 작업실 확인해 줘"라고 할 때 | 피클 |

한도를 안 쓰는 것: 상태·한도 조회, 캐릭터 움직임, 대화 목록, 가져오기, 알림, 백업, 작업 공간 만들기·변경 보기·정리, 중단, 답장 확인, 자동 실행.
