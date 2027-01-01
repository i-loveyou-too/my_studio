# MAC_HANDOFF — Mac에서 이어 할 일 (순서대로)

## 진행 상황 (2026-12-29)
- ✅ A1~A3 완료 (사용자, 두 번 실행: 05:59Z Codex만, 06:10Z Codex·Claude Code 2.1.358·agy 1.6.5).
- ✅ **B1 Codex, B2 Antigravity 한도 JSON, B3 Claude 인증·과금 확인은 클라우드에서 끝남** (`docs/evidence/2026-12-29-codex.md`, `2026-12-29-claude-agy.md`). Mac 세션에서 다시 할 필요 없음.
- 🔁 `runner/probe/mac_probe.py`가 바뀌었음(계정·조직 ID, 세션 ID, pid, userAgent, Mac 사용자 경로를 지우고 agy 그룹 이름은 남김). 다시 돌릴 일이 있으면 **새 파일로 교체**한 뒤 실행.
- 🧹 Mac에 남은 두 evidence 폴더에 지워지지 않은 값이 있음: `codex_rpc.json`의 `accountId`, `codex_schema.json`의 Mac 사용자 이름이 든 경로, (06:10Z 폴더) `claude_auth_status.json`의 `orgId`·`storedLoginOrganizationUuid`, `claude_agents.json`의 `sessionId`·`pid`. 필요한 내용은 저장소로 옮겼으니 두 폴더를 지워도 됨.
- ▶ 남은 Mac 일: B5(서버+Runner 관찰 모드, 사용량 0), B6(평소 작업으로 저절로 확인, 사용량 0), B7(선택), B8(클라우드 가능).
- 🔒 한도 규칙: 시킨 일 외에는 Studio가 모델 턴·프롬프트·유료 호출을 시작하지 않는다. 코드에서 막혀 있고 `services/api/tests/test_no_quota_spend.py`가 검사한다.

목표: Mac Claude Code 세션이 **플랜 사용량을 최소로** 쓰도록, 클라우드에서 할 수 있는 건 다 해 두었다. 아래 단계 중 **A는 사용자가 터미널에서 직접** 하면 Claude 사용량이 0이다. **B부터** Claude Code 세션이 필요하다.

표시: 🟢 읽기 전용·한도 0 · 🔴 사용자 동의 필요(설정 변경·설치·계정). 모델 턴을 쓰는 단계는 없다.

---

## A. 사용자가 직접 (Claude 사용량 0)

### A1. 폴더를 Mac으로 가져오기
`nyang-studio/` 폴더 전체. 방법은 둘 중 하나: Claude Duet 파일에서 내려받기, 또는 (원하면) 비공개 GitHub 저장소 `nyang-studio`를 만들어 거기서 clone. 저장소 생성은 사용자가 결정할 일이라 클라우드에서 하지 않았다.

### A2. 설치 여부만 확인 🟢
```bash
which codex claude agy python3
```
없는 도구는 **새로 설치하지 않는다** (spec §19). 없는 공급자는 B 단계에서 건너뛴다.

### A3. 읽기 전용 점검 스크립트 실행 🟢
```bash
cd nyang-studio
python3 -I runner/probe/mac_probe.py
```
- 하는 일: 각 CLI 버전·help, `codex app-server generate-json-schema`, app-server `initialize` → `account/rateLimits/read` → `thread/list`(5개, id/상태만), `claude auth status`, `claude agents --json`, `agy login --status`, `agy usage --json`
- 안 하는 일: 설치·업데이트·로그인/로그아웃·설정 변경·프롬프트 전송·인증 파일/쿠키/transcript 읽기
- 결과: `runner/probe/evidence/<시각>/` — 이메일·계정명·제목·미리보기·경로는 지워서 저장. **열어 보고 남기기 싫은 게 있으면 지운 뒤** B로 넘긴다.
- `agy usage`는 2026-12-29 실측에서 num_turns 0, 토큰 0이었다 (모델 턴 안 씀).

---

## B. Mac Claude Code 세션 (플랜 사용량 사용)

세션 시작 시 이 파일과 `README.md`, `docs/research/CAPABILITY_MATRIX.md`, 최신 `runner/probe/evidence/*/`만 읽게 한다. 다른 저장소·AIMON·`~/.claude`·`~/.codex` 설정은 **읽지도 고치지도 않는다.**

### B1. Codex 필드명 고정 🟢 — ✅ 클라우드에서 완료 (2026-12-29)
1. `evidence/*/codex-schema/`에서 `account/rateLimits/read` 응답, `account/rateLimits/updated`, `thread/tokenUsage/updated`, `item/*/requestApproval` 타입과 `thread/start` 파라미터 이름을 찾는다.
2. `services/api/nyang_studio/adapters/codex.py`의 필드명(usedPercent, windowDurationMins, resetsAt, rateLimitsByLimitId, tokenUsage.last/modelContextWindow, approval 메서드명)과 비교해 다르면 고친다.
3. `evidence/*/codex_rpc.json`의 실제 응답 모양으로 `fixtures/codex/`에 새 fixture를 추가(`pinned_to_installed_version: true`, `installed_version` 기록, 값은 그대로 두되 id는 가명으로).
4. `pytest -q` 통과 확인.

### B2. Antigravity 한도 JSON 고정 🟢 — ✅ 클라우드에서 완료 (agy 1.6.5)
1. `evidence/*/agy_usage.json`의 `parsed_sanitized` 키 이름 확인.
2. `adapters/antigravity.py`의 키 후보 목록을 실제 키로 좁히고 `source`의 `schema_unpinned` 제거, quality를 `verified`로.
3. 로그인 방식이 Gemini API key라 조회가 안 되면 그대로 `unavailable`로 둔다 (문서상 정상).
4. `agy acp --help` 결과로 ACP 메서드가 표준과 같은지 메모.

### B3. Claude Code 인증·한도 경로 확인 🟢 — ✅ 클라우드에서 완료 (Pro, claude.ai 로그인)
1. `evidence/*/claude_auth_status.json`의 `authMethod` → `claude.ai`면 billing=subscription, `api_key`면 API 과금(예산 가드 대상).
2. statusline `rate_limits`는 Pro/Max/Ultra + 세션 첫 응답 이후에만 온다. 없으면 `unavailable`이 맞다.

### B4. capability 상태 갱신 🟢 — ✅ Codex OBSERVE·QUOTA, Claude OBSERVE, AGY QUOTA 갱신 완료
- 실제로 확인된 항목만 `verification=device_verified`로 올리고 `docs/evidence/YYYY-MM-DD.md`에 버전·명령·관측 시각·결과·제약을 남긴다 (spec §0.9). 확인 못 한 건 그대로 둔다.

### B5. 서버 + Runner 관찰 모드 실행 🟢
```bash
cd services/api && python3 -m venv .venv && .venv/bin/pip install -r requirements.txt   # 🔴 venv 안에 fastapi 등 설치 — 사용자 OK 받고
.venv/bin/uvicorn nyang_studio.api.app:app --host 127.0.0.1 --port 8765
# 다른 터미널
export NYANG_RUNNER_TOKEN=$(python3 -c "import secrets;print(secrets.token_urlsafe(24))")
export NYANG_HOOK_TOKEN=$(python3 -c "import secrets;print(secrets.token_urlsafe(24))")
cd runner && ../.venv/bin/python -s -m nyang_runner --server http://127.0.0.1:8787
```
> 2026-12-29 v0.2.0부터는 `docs/USER_STEPS.md`의 명령을 쓴다(포트 8787, `python -m nyang_studio serve`, Python 3.11 이상 필요 — 이 Mac 기본 python3는 3.9.6). 아래 옛 명령은 기록용.
- 서버도 같은 `NYANG_RUNNER_TOKEN`으로 실행해야 한다(`NYANG_RUNNER_TOKEN=... uvicorn ...`).
- Runner는 stdlib만 써서 추가 설치가 없다. 보내는 요청은 무료 읽기뿐이다: Codex `thread/list`·`account/rateLimits/read`(허용 목록 밖은 거부), `agy usage --json`, `claude agents --json`.
- 확인: `curl -s http://127.0.0.1:8765/api/v1/workspace/snapshot | python3 -m json.tool` 에서 codex 한도가 Codex 앱 `/status` 화면 값과 같은지 시각과 함께 비교 (spec §18 실제 연결).

### B6. 실시간 이벤트는 평소 작업으로 저절로 확인 🟢 — 한도를 따로 쓰지 않음
> 사용자 규칙 (2026-12-29): **내가 시킨 일 외에는 한도를 쓰지 않는다.** 확인용 짧은 작업은 돌리지 않는다.

B5의 Runner를 켜 둔 채 평소처럼 일하면, 그 작업에서 나오는 이벤트를 받아 기록한다. Studio가 새로 시작하는 작업은 없다.
| 서비스 | 평소 작업에서 받는 것 | 받는 방법 (추가 한도 0) |
|---|---|---|
| Codex | 스레드 활동·상태 변화 | Runner가 1분마다 `thread/list`를 다시 읽어 `updatedAt`·상태 변화를 감지. 턴 단위 이벤트(도구·테스트·승인)는 같은 app-server에 붙은 작업만 보이므로, 원하면 평소 작업을 `codex --remote`로 Runner의 app-server에 붙이는 방법을 검토 (아직 미확인) |
| Claude Code | 세션 목록 + hook 이벤트 + statusline 한도 | 세션 목록은 `claude agents --json`을 1분마다 읽음. hook·한도는 **사용자가 자기 일로 Claude Code를 열 때** `claude --settings "$(python3 -I -m nyang_runner --print-claude-settings)"`로 열면 받음 (그 작업의 한도만 씀, 추가 없음). 매번 쓰기 번거로우면 B7 |
| Antigravity | 한도 | `agy usage --json` 5분마다 (관측 결과 num_turns 0, 토큰 0). 세션 이벤트는 Studio 소유 ACP 세션에서만 오므로 지금은 받지 않음 |

이벤트가 처음 들어오면 `docs/evidence/`에 기록하고 그 항목만 `device_verified`로 올린다.

### B7. (선택) 사용자가 직접 연 Claude Code 터미널 세션까지 보기 🔴
`~/.claude/settings.json`에 http hook 추가가 필요하다. **기존 파일 백업 → diff 보여주기 → 사용자 승인** 후에만. 기존 hooks/statusline은 덮지 않고 병합.

### B8. 라이선스 마무리 🟢 (클라우드에서도 가능)
`xiangking/agent-pet` 라이선스, CodexBar·Vibe Kanban LICENSE 원문 확인. 이번엔 웹 조회 한도로 못 읽었다. **Mac이 아니어도 되니 클라우드 작업으로 다시 시도해도 된다.**

---

### C2. 채팅 실제 연결 (사용자가 원할 때) 🔴
> 최신 명령·순서: **`docs/USER_STEPS.md`** (A-1~A-11, Crosswalk B, 피클 C). 아래는 v0.1.0 기록.
계획: `docs/PLAN_CHAT_WORKSPACE.md`. 테스트용 프롬프트는 없다 — 첫 확인은 사용자가 실제로 시키는 일로.
```bash
export NYANG_RUNNER_TOKEN=...   # 서버와 Runner가 같은 값
NYANG_RUNNER_TOKEN=$NYANG_RUNNER_TOKEN .venv/bin/uvicorn nyang_studio.api.app:app --host 127.0.0.1 --port 8765
cd runner && python3 -I -m nyang_runner --server http://127.0.0.1:8765 --chat
```
1. 화면 설정에서 "모델 호출 켜기" (기본 꺼짐). 끄거나 비상 정지하면 대기 중 명령은 버려진다.
2. 친구를 클릭해 실제 일을 시키면, 그 응답이 첫 증거다. 모양이 다르면 `chat/stream.py`를 고친다(클라우드 작업 가능).
3. Runner는 1회용 표가 맞는 명령만 실행한다. 거부되면 대화에 "Runner refused" 메시지가 뜬다.
4. (선택) Crosswalk: `docs/research/CROSSWALK_2026-12-29.md`의 사용자 단계 후 `export NYANG_CROSSWALK_KEY=...`를 서버 실행 전에.

## Muse / Pickle / ChatGPT Dots
Mac에서 할 일 없음. 공식 외부 연동이 없다(2026-12-29 재조사, `docs/research/MANUAL_PROVIDERS_2026-12-29.md`). 사용자가 원하면 Crosswalk로 글 주고받기 가능(C2-4), 아니면 manual(브리프 복사·결과 import·상태 직접 기록). 기존 도라미·햄토리·모몽가·여우 프로필은 이름·역할 그대로 등록돼 있다. 스킨은 `skin.user-import-pending` — 사용자가 권리 있는 이미지를 줄 때 교체.

## 사용자 동의가 필요한 것 모음
1. 비공개 GitHub 저장소 생성 (A1, 선택)
2. venv에 Python 패키지 설치 (B5)
3. `~/.claude/settings.json` 수정 (B7, 선택)
4. 사용자가 시킨 작업의 실행(dispatch) — 기본 OFF, 시킨 작업 ID 없이는 코드가 거부
5. 유료 API 실행 — 기본 OFF, 예산 가드가 확인 요구

## 예상 범위 (Claude Code 세션)
- 필수(B1~B5): 파일 읽기 약 20개, 어댑터 2~3개 수정, fixture 3~5개 추가, 테스트 재실행, 증거 문서 1개. 큰 설계·코드 작성은 없음.
- 선택(B7~B8): 설정 파일 1개 병합. **모델 턴을 쓰는 단계는 없음.**
- 하지 않을 것: 프런트 구현, DB·인증, 작업 실행(dispatch) 기능 — 다음 단계.
