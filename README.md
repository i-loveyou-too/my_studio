# 냥's 작업실 (NYANG STUDIO) — backend & 연동 계약 (v0.5.0)

> 상태: **Phase 0.0 + 0.1 백엔드 뼈대.** 사용자 Mac에서 읽은 실제 출력으로 고정한 것: Codex 0.174.0-alpha.17 한도·세션 목록, Claude Code 2.1.358 세션 목록·인증, Antigravity 1.6.5 한도 (`docs/evidence/`). 나머지는 `doc_only`/`fixture_tested`. 다음 단계는 `MAC_HANDOFF.md`.

## 바로 켜기 (Mac)
1. Finder에서 이 폴더의 **`start-nyang.command`를 더블클릭**한다. (처음 한 번은 준비에 1분쯤 걸린다. macOS가 막으면 오른쪽 클릭 → 열기.)
2. 브라우저가 열리면 친구를 누르고, 일할 폴더를 한 번 적는다.
3. **모델 호출 켜기**를 누르고 지시를 보낸다.

서버와 Runner가 함께 켜지고, 창을 닫으면 함께 꺼진다. 켜 두는 것만으로는 AI를 부르지 않는다. Python 3.11 이상과, 쓰려는 CLI(`codex`·`claude`·`agy`)의 **구독 로그인**이 필요하다.

## v0.5.0 (2027-01-01): 실제로 쓸 수 있게
- 친구를 누르면 첫 프로젝트 만들기부터 대화까지 이어짐. 프로젝트에 폴더 더하기
- 실패하면 대화에 이유와 할 일을 보여 줌. 한 친구의 오류·느린 CLI가 다른 친구를 막지 않음
- Mac Runner 상태(꺼짐·보기만·채팅 가능·CLI 설치 여부) 표시, 꺼져 있으면 보내지 않고 글을 남겨 둠
- 하치와레(Claude Code)의 파일 수정·명령 실행을 화면에서 승인·거절
- **내 AI 구독** 화면: 구독별 사용 가능 여부와 남은 한도, 한도가 넉넉한 친구 고르기(AI 안 부름)
- 구독 로그인만 사용: Runner가 API 과금 키(`ANTHROPIC_API_KEY`, `OPENAI_API_KEY` 등)를 CLI에 넘기지 않음
- 실제 작업실에서 데모 표시를 걷어 냄

## 들어 있는 것
| 경로 | 내용 |
|---|---|
| `docs/research/CAPABILITY_MATRIX.md` | 6개 공급자 × 9개 capability, 공식 경로·신뢰도·출처·읽은 시각 |
| `docs/research/LICENSES.md` | 참고 저장소 8개 코드/에셋 라이선스와 재사용 결정, 자체 의존성 |
| `docs/adr/0001~0006` | 공식 경로만, capability flag, 한도 정규화, 예산 가드, manual 공급자, Runner 경계 |
| `docs/api/EVENTS.md` | 이벤트·상태 머신·SSE·한도 계약, 상태→모션 매핑 제안 |
| `packages/contracts/` | 생성된 `openapi.json`, JSON Schema 10종, DEMO 예시 응답 4종 (**프런트는 여기서 타입 생성**) |
| `fixtures/<provider>/` | 공식 문서 기반으로 만든 sanitized DEMO fixture 15개 (`_fixture.DEMO_FIXTURE=true`) |
| `services/api/nyang_studio/` | FastAPI 앱, 도메인 모델, 상태 머신, 한도 정규화, 예산 가드, 공급자 어댑터 6개, 인메모리 store |
| `services/api/tests/`, `runner/tests/` | 테스트 (가짜 app-server로 Runner→API 끝까지 포함) + `packages/contracts/bridge/test_bridge.mjs` |
| `packages/contracts/bridge/` | 시안(prototype)에 붙이는 브리지: snapshot → 치이카와·Codex 한도 표시 데이터 (`prototype-bridge.js`, 예시 `codex_real_shape_snapshot.js`) |
| `docs/evidence/` | 실기기 증거 요약과 Codex 0.174.0-alpha.17 스키마 일부 |
| `runner/probe/mac_probe.py` | Mac에서 사용자가 직접 돌리는 읽기 전용 점검 (stdlib, 설치 없음, 모델 턴 없음) |
| `runner/nyang_runner/` | 관찰 모드 Runner: Codex app-server 브리지(무료 읽기 허용 목록), Claude 세션 목록 폴링, AGY 한도 폴링, Claude http hook 수신(127.0.0.1·토큰), 디스크 spool |
| `scripts/` | 계약·예시 내보내기 |

## 채팅 작업 공간 (C1, 2026-12-29)
캐릭터를 눌러 그 AI와 직접 대화: `services/api/nyang_studio/chat/`, `api/chat_routes.py`, `runner/nyang_runner/executor.py`.
계획 `docs/PLAN_CHAT_WORKSPACE.md`, 화면용 계약 `docs/api/CHAT_API.md` + `packages/contracts/`.
**모델은 사용자가 누른 동작마다 발급되는 1회용 표가 있어야만 호출된다** (서버와 Mac 실행기 양쪽에서 검사).

## v0.4.0 (2026-12-29): Docker 없는 경량 배포 — https://aimon.teamzsoft.com/nyangstudio/
- nginx(정적 화면·HTTPS·로그인 횟수 제한) + PM2 + Python venv — ADR 0011, `deploy/lite/nyang-studio.sh`
- API와 피클 연결을 한 프로세스로(`serve --with-agent-link`, 약 70MB). 기본 기록은 SQLite, 기존 PostgreSQL이 있으면 독립 DB·계정
- 기존 aimon HTTPS server 블록에 include 한 줄만 (백업·nginx -t·되돌리기). check / install / verify / publish / unpublish / nginx-restore / update / rollback / status / backup / uninstall
- 피클(모몽가)은 Crosswalk 없이 대화를 열고 자체 에이전트 연결로 맡김
- 디자인 프리셋 스킨(`apps/web/presets/`) 포함
- **경림님이 할 일: `docs/USER_STEPS.md`** (Docker 방식은 `docs/USER_STEPS_DOCKER.md`)

## v0.3.0 (2026-12-29): 냥핸드 서버 배포 구조
- 서버(웹·API·PostgreSQL·Crosswalk·피클)와 Mac Runner로 나눔 — ADR 0010, `deploy/server/`
- Crosswalk 친구(Muse·요밍): 업무 배정·메시지·답장 확인·상태 확인, 친구 카드(연결 상태·마지막 활동)
- 비밀번호 로그인, 비밀값 암호화, Runner는 https로 밖으로만 연결·첨부 sha 다운로드·`--roots`
- 통합 ZIP: `python -I scripts/build_bundle.py` (화면 포함, 개인 정보 검사)

## v0.2.0 (2026-12-29): C3~C7 클라우드 부분
- 기록 영구 저장(SQLite, 백업·복구) — ADR 0007
- 사용자 지시 위조 막기(브라우저 연결 코드·CSRF·출처·Host·동작 id 지문·연속 클릭 제한) — ADR 0008
- 기존 AI 대화 가져오기, 작업 끝·승인 필요 알림(화면+Mac 배너), git worktree 작업 공간
- Mac 자동 실행 `deploy/macos/`, 명령줄 `python -m nyang_studio …`
- 피클용 에이전트 연결 서버(REST+MCP, 기본 꺼짐) — ADR 0009, 조사 `docs/research/PICKLE_MCP_2026-12-29.md`
- 화면 클라이언트 `packages/contracts/bridge/nyang-chat-client.js`, 계약 v2 `docs/api/CHAT_API.md`
- **경림님이 할 일 전체: `docs/USER_STEPS.md`** (서버는 Python 3.11 이상 필요)

## 실행 (개발용)
```bash
cd services/api
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python -m pytest -q          # repo 루트에서 전체 실행 (pytest.ini)
node packages/contracts/bridge/test_bridge.mjs && node packages/contracts/bridge/test_chat_client.mjs
PYTHONPATH=services/api .venv/bin/python -s -m nyang_studio serve     # http://127.0.0.1:8787/api/v1/docs
# DEMO 화면 데이터: ?workspace=demo  (live는 실제 Runner 데이터만)
```
DEMO 워크스페이스를 채우려면 앱 시작 시 `nyang_studio.demo.seed_demo(store)`를 호출하거나 `scripts/export_demo_snapshot.py`의 예시 JSON을 쓴다.

계약 다시 만들기 (repo 루트에서): `python -I scripts/export_contracts.py && python -I scripts/export_demo_snapshot.py`

## 공급자 어댑터 현황
| 친구 | 공급자 | 어댑터 | 실제 연결 |
|---|---|---|---|
| 치이카와 | Codex | app-server JSON-RPC: thread/list, thread/status/changed, turn/item 알림, 승인 요청·해제, tokenUsage, rateLimits(+planType, 한도 도달) | **Mac 확인: 한도·세션 목록** (0.174.0-alpha.17 스키마 고정). 실시간 턴 이벤트는 관측 전 |
| 하치와레 | Claude Code | hook payload, statusline JSON, stream-json, `auth status` → 과금 모드·플랜, `agents --json` 세션 목록, 세션 한정 `--settings` hook 주입 | **Mac 확인: 세션 목록·인증(Pro)** (2.1.358). hook·한도 값은 관측 전 |
| 우사기 | Antigravity | `agy usage --json`(실제 groups/buckets 형태 고정), ACP 메시지 | **Mac 확인: 한도** (1.6.5, 모델 턴 0). ACP는 관측 전 |
| 도라미·햄토리 | Muse | manual: 브리프, 상태 수동 기록, 결과 import | manual (자동 조회 경로 없음) |
| 모몽가 | Pickle | manual | manual |
| 여우 | ChatGPT Dots | manual | manual |

## 지키는 원칙 (코드로 강제한 것)
- **시킨 일 외에는 한도를 쓰지 않는다** (사용자 규칙 2026-12-29): 점검·폴링은 무료 읽기만, 실행 명령은 기본 OFF이고 사용자가 시킨 작업 ID 없이는 만들어지지 않음. `test_no_quota_spend.py`가 검사.
- 인증 파일·쿠키·transcript를 읽지 않는다. 경로만 남는 cwd는 마지막 폴더 이름만.
- 모르는 한도는 `unavailable`; `unavailable`이면 숫자를 못 넣게 모델이 막는다.
- 같은 계정 한도는 한 번만 (계정+model_group+bucket, 최신 관측).
- 컨텍스트 분모로 누적 토큰을 쓰지 않는다. Claude 퍼센트는 auto-compact 창 기준이라고 표시.
- 예산: 25,000원 안내, 30,000원 중단, 50,000원 절대 상한(정책 객체가 초과 설정을 거부), API 자동 전환 OFF, 과금 모드/가격 모르면 거부, idempotency key, 동시 예약 lock.
- 위험 실행 거부: Codex `approvalPolicy=never`/full access, Claude `bypassPermissions`, AGY skip-permissions 인자를 만들지 않는다.
- fixture는 demo 워크스페이스에만; live 수집은 Runner 토큰 필요.
- 작업 COMPLETED는 acceptance 통과 없이 불가.

## 아직 없는 것 (다음 단계)
인증/페어링(지금은 토큰 1개), PostgreSQL·Alembic·outbox, tasks/runs/dispatch API, worktree, WS Runner 채널, 실제 Runner 프로세스, memories/schedules/scene-layouts API, 프런트 연결. 형제 작업(디자인 시안)은 `nyang-studio-prototype/`에 있고 이 폴더와 별개다.

## 롤백
이 폴더는 독립 프로젝트다. 다른 저장소·AIMON·사용자 설정을 바꾸지 않았으므로 폴더를 지우면 원래 상태다.
