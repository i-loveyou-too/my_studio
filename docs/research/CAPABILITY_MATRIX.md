# 공급자별 연동 가능성 매트릭스 (Phase 0.0, 클라우드 조사판)

- 작성: 2026-12-29 (KST), 공개 문서만 조사. **설치 버전·계정에서 실측한 값이 아니다.**
- 이 표의 `verified`는 "공식 문서에 있다"는 뜻이다. 실제 계정·설치 버전에서 확인되면 `MAC_HANDOFF.md` 절차로 `docs/evidence/`에 증거를 남기고 그때 상태를 올린다.
- 신뢰도: **H** 공식 문서 직접 확인 / **M** 공식 PR·2차 출처·문서 일부만 확인 / **L** 추정, 반드시 실측.
- `observed_at`은 이번에 읽은 문서 사본의 시각(UTC)이다. 사본이 오래됐을 수 있으므로 Mac에서 `--help`와 schema 생성으로 다시 확인한다.

## 1. 요약표 (capability flag)

값: `supported`(공식 경로 있음, 실측 필요) · `partial`(일부 조건/Studio 소유 세션만) · `manual`(사용자 가져오기) · `unsupported` · `unknown`

| capability | Codex (치이카와) | Claude Code (하치와레) | Antigravity (우사기) | Muse (도라미·햄토리) | Pickle (모몽가) | ChatGPT Dots (여우) |
|---|---|---|---|---|---|---|
| OBSERVE (세션 상태) | supported · app-server `thread/list`·`thread/status/changed`·알림 — **Mac 확인 (thread/list)** | supported · hooks (+statusline), `claude agents --json` — **Mac 확인 (세션 목록, 2.1.358)** | partial · Studio 소유 ACP/print 세션만 확실, 기존 GUI 세션은 unknown | manual | manual | manual |
| DISPATCH (작업 시작) | supported · `thread/start`+`turn/start` | supported · `claude -p --output-format stream-json` | supported · `agy acp` 또는 `agy -p` | manual (브리프 복사) | manual | manual |
| APPROVE (승인 회신) | supported · 서버→클라이언트 approval request | partial · `PermissionRequest` hook / stream-json 권한 처리, 터미널 세션은 관찰만 | partial · ACP `session/request_permission` (L) | unsupported | unsupported (앱 내부) | unsupported (앱 내부) |
| CANCEL | supported · `turn/interrupt` | partial · Studio가 띄운 프로세스만 (SIGINT) | partial · ACP `session/cancel` (M) | unsupported | unsupported | unsupported |
| RESUME | supported · `thread/resume` | supported · `-r <session>` | supported · `--conversation <id>`, `-c` | unsupported | unsupported | unsupported |
| QUOTA (구독 한도) | supported · `account/rateLimits/read` — **Mac 확인 2026-12-29** | partial · statusline `rate_limits` (계정은 Pro로 확인, 값은 첫 응답 이후·관측 전) | supported · `agy usage --json` — **Mac 확인 (agy 1.6.5, 모델 턴 0)** | unknown | unknown | unknown |
| CONTEXT | partial · `thread/tokenUsage/updated` (스키마 고정, 실시간 관측 전) | supported · statusline `context_window`, hook `context_window.context_window_size` | unknown · ACP/stream-json 필드 실측 필요 | unsupported | unsupported | unsupported |
| IMPORT (결과 가져오기) | supported · `thread/read`, `thread/items/list` | supported · transcript_path (기본 OFF) | partial · `agy conversations list` | manual · 공유 링크/파일 | manual | manual · 공유 링크 |
| DEEP_LINK | unknown | unknown (`claude --desktop -r`는 Desktop 앱 열기) | unknown | supported · 서비스 열기 링크 | supported · 앱 링크 | supported · ChatGPT 링크 |

> 단순 외부 링크는 DEEP_LINK일 뿐이고 "연동됨"으로 표시하지 않는다 (spec §5).

## 2. Codex — 치이카와

| 항목 | 내용 | 신뢰도 | 출처 / observed_at |
|---|---|---|---|
| 실행 | `codex app-server` (stdio 기본), `--listen ws://127.0.0.1:4500`, Unix socket | H | learn.chatgpt.com/docs/app-server · 2026-12-29 03:25 |
| 핸드셰이크 | 연결마다 `initialize`(clientInfo name/title/version) → `initialized` 알림. 이전 요청은 `Not initialized` 오류 | H | 同 |
| 스레드 조회 | `thread/list` (`sourceKinds` 생략 시 `cli`,`vscode` = 사용자가 직접 연 CLI/IDE 스레드), `thread/loaded/list`, `thread/read`(구독 없이 메타데이터), `thread/turns/list`, `thread/items/list` | H | 同 |
| 스레드 상태 | `notLoaded` / `idle` / `systemError` / `active`(+`activeFlags`) | H | 同 |
| 실행·중단 | `thread/start`(→`thread/started`, 자동 구독), `turn/start`, `turn/steer`, `turn/interrupt`(턴이 `status:"interrupted"`로 끝남), `thread/resume`, `thread/fork` | H | 同, github.com/openai/codex app-server README (2026-10-03 사본) |
| 알림 | `turn/started`, `turn/completed`, `item/started`, `item/completed` | H | 同 |
| 토큰/컨텍스트 | `thread/tokenUsage/updated` → tokenUsage{total,last,modelContextWindow} | H (스키마) | codex-cli 0.174.0-alpha.17 schema, 2026-12-29 |
| 한도 | `account/rateLimits/read` → `rateLimits`·`rateLimitsByLimitId{limitId, planType, rateLimitReachedType, primary/secondary{usedPercent, windowDurationMins, resetsAt}}` | **H (실기기)** | 사용자 Mac 2026-12-29 05:59Z, `docs/evidence/2026-12-29-codex.md` |
| 승인 | `item/commandExecution|fileChange|permissions/requestApproval`, `item/tool/requestUserInput`, 해제 알림 `serverRequest/resolved` | H (스키마) | codex-cli 0.174.0-alpha.17 schema |
| 스키마 | `codex app-server generate-json-schema --out DIR`, `generate-ts --out DIR` — **설치 버전별로 다름** | H | 同 |
| 실험 API | `experimentalApi` opt-in 필요한 메서드 다수 — 사용하지 않음 | H | README |
| 금지 경로 | `~/.codex/auth.json` 토큰을 읽어 `chatgpt.com/backend-api/...` 직접 호출하는 방식(일부 오픈소스 사용) — spec §0.4 위반, 사용 안 함 | — | docs.rs codexusage 0.4.0 |

**결정:** 1차 OBSERVE/QUOTA/DISPATCH 모두 app-server 하나로. 남은 % = 100 − usedPercent, 0–100 범위 밖이면 `quality=unavailable`. 계정 한도는 계정 단위로 한 번만 저장.

## 3. Claude Code — 하치와레

| 항목 | 내용 | 신뢰도 | 출처 / observed_at |
|---|---|---|---|
| Hook 이벤트 | SessionStart(startup/resume/clear/compact/fork), UserPromptSubmit, PreToolUse, PermissionRequest, PermissionDenied, PostToolUse, PostToolUseFailure, PostToolBatch, Notification(permission_prompt/idle_prompt/…), SubagentStart/Stop, TaskCreated/Completed, Stop, StopFailure, Interrupt, PreCompact/PostCompact, Pre/PostModelSwitch, SessionEnd 등 35개 | H | code.claude.com/docs/en/hooks |
| 공통 입력 | session_id, prompt_id, transcript_path, cwd, permission_mode, effort.level, model, context_window.context_window_size, hook_event_name, agent_id/agent_type | H | 同 |
| Hook 종류 | command / **http (JSON POST)** / mcp_tool / prompt / agent | H | 同 |
| 설정 위치 | `~/.claude/settings.json`, `.claude/settings.json`, `.claude/settings.local.json`, managed, plugin | H | 同 |
| 사용자 설정 보존 | `claude --settings <file|json>` 로 세션 한정 주입 가능(목록은 병합). → **Studio가 띄우는 세션은 사용자 파일을 건드리지 않고 hook 주입** | H | code.claude.com/docs/en/cli-reference |
| 터미널 세션 관찰 | 사용자가 직접 띄운 세션까지 보려면 `~/.claude/settings.json`에 hook 추가 필요 → **diff·백업·사용자 승인 후** | H | spec §5.2 |
| statusline | stdin JSON: session_id, model.id, version, cost.total_cost_usd, context_window{total_input_tokens, context_window_size, used_percentage, remaining_percentage, current_usage}, rate_limits{five_hour, seven_day, spend_limit}{used_percentage, resets_at(epoch s)} | H | code.claude.com/docs/en/statusline (2.1.90 예시) |
| statusline 주의 | `used_percentage`는 v2.1.336부터 **auto-compact 창 기준**. 모델 전체 창 기준은 total_input_tokens/context_window_size. `rate_limits`는 Pro/Max/Ultra만, 세션 첫 응답 후, 창별로 없을 수 있음, resets_at 지나면 빠짐. `cost.total_cost_usd`는 추정치(청구액 아님) | H | 同 |
| 비대화 실행 | `claude -p --output-format stream-json --verbose`, `--input-format stream-json`, `--max-turns`, `--max-budget-usd`(클라이언트 추정 기준), `--permission-mode`, `--session-id <uuid>`, `-r`, `--no-session-persistence` | H | cli-reference |
| 세션 목록 | `claude agents --json` (활성 백그라운드 세션, `--all`은 완료 포함) | H | 同 |
| 인증 상태 | `claude auth status` → JSON `authMethod`(none/claude.ai/oauth_token/api_key/api_key_helper/third_party), `loginExpiresAt` → **billing_mode 판별에 사용** | H | 同 |
| 금지 | `--dangerously-skip-permissions`/`bypassPermissions`로 실행 금지(spec §5.2) | — | — |

**결정:** 관찰 = hook(http 타입 → localhost Runner 소켓) + statusline 브리지(사용자 기존 statusline이 있으면 감싸기만). 비용은 `estimate`로만 표시. `authMethod=api_key`면 API 과금 모드 → 예산 가드 대상.

## 4. Google Antigravity — 우사기

| 항목 | 내용 | 신뢰도 | 출처 / observed_at |
|---|---|---|---|
| 한도 | `agy usage --json` (= `agy -p "/usage"`), `--output-format text|json|stream-json`. 한도별 한 행: model group, limit, 남은 양(% 또는 count), reset | H | antigravity.google/docs/cli/commands/usage · 2026-12-29 03:27 |
| 한도 JSON 필드명 | `command.data.groups[{name, buckets[{id, name, window, remaining_fraction, reset_time?}]}]` + TSV `response` | **H (실기기)** | 사용자 Mac 2026-12-29 06:10Z, `docs/evidence/2026-12-29-claude-agy.md` |
| 불가 조건 | Gemini API key 로그인 시 `agy usage` 불가 (AI Studio 안내). ACP에서는 Agent Platform 인증도 불가 | H | 同 |
| 비대화 실행 | `-p/--print/--prompt`, `--output-format stream-json`, `--input-format stream-json`, `--print-timeout`, `--mode accept-edits|auto|plan`, `--sandbox`, `--conversation <id>`, `-c` | H | antigravity.google/docs/cli/reference · 2026-12-28 22:13 |
| ACP | `agy acp` (Agent Client Protocol stdio 서버) → 표준 ACP: initialize, session/new, session/prompt, session/update 알림, session/request_permission, session/cancel | H(명령) / M(메서드는 ACP 표준 기준) | 同 |
| 인증 확인 | `agy login --status` (exit 0/1) | H | 同 |
| 대화 목록 | `agy conversations list` | H (명령) / L (출력 형식) | 同 |
| 공유 서버 | `agy server status`, `--server`/`--no-server`, `agy agentview --needs-you` | H | 同 |
| 금지 | `--dangerously-skip-permissions` 사용 금지 | — | — |

**결정:** QUOTA는 `agy usage --json` 주기 조회(기본 5분, 모델 턴 소모 없음 가정 → Mac에서 확인). OBSERVE/DISPATCH는 Studio 소유 ACP 세션부터. IDE/GUI 기존 세션 관찰은 `unknown`으로 둔다. model group 이름은 받은 그대로 저장, UI 하드코딩 금지.

## 5. Muse — 도라미·햄토리

| 항목 | 내용 | 신뢰도 | 출처 |
|---|---|---|---|
| 제품 | Meta 개인 에이전트, 2026-09-08 출시 | H | ai.meta.com/muse, techcrunch 2026-09-23 |
| 외부 → Muse 상태 조회/지시 API | **확인 안 됨.** 공개된 Connector Platform은 Muse가 바깥 서비스(GitHub, Notion, 쇼핑 등)를 **호출**하는 방향 | H (방향) | techcrunch 2026-09-23 |
| 사용자 custom connector | 사용자가 Muse에게 MCP URL/OpenAPI를 주면 Muse가 클라우드 VM에서 클라이언트를 만듦. 노트북 로컬 서버에는 접근 불가 → 공개 HTTPS 필요 | M | parallel.ai 가이드 |
| Muse Code | Meta 터미널 에이전트, `~/.config/muse/settings.json`의 mcpServers | M | 同 |

**결정:** 1차 `manual` — 브리프 복사, 결과 파일/공유 링크 import, 사용자가 "완료" 표시. 확장 후보(ADR-0005): ① Muse가 이미 쓰는 GitHub/Notion 커넥터에 결과를 남기게 하고 Studio가 그 저장소/페이지를 읽기 전용 import, ② 공개 HTTPS "보고용" MCP 엔드포인트 — 공개 노출이 필요해 보안 검토·사용자 승인 전엔 하지 않음. Muse Code는 별도 공급자 후보로만 기록(이번 범위 밖).

## 6. Pickle — 모몽가

| 항목 | 내용 | 신뢰도 | 출처 |
|---|---|---|---|
| 제품 | Pickle, Inc. 개인 에이전트 앱(전화·예약·주문, 사용자 승인) | H | Play 스토어 (2026-10-23 업데이트) |
| 개발자 API/내보내기 | 언급 없음 | H(없음을 확인한 범위) | 同 |

**결정:** `manual`. 전화·구매·예약은 Pickle 앱 안에서 사용자 승인으로만. Studio는 브리프 복사 + 결과 수동 기록.

**2026-12-29 추가:** 국내 실측 사례(BizSpring)와 Crosswalk 안내에 따르면 피클은 사용자가 시킬 때 볼트 키로 바깥 HTTP 도구(REST, MCP 주소)를 부를 수 있다(피클 공식 문서는 아직 없음). 그래서 Studio 자체 에이전트 연결 서버를 추가했다(`docs/research/PICKLE_MCP_2026-12-29.md`, ADR 0009). 바깥에서 피클을 즉시 실행하는 방법은 없다.

## 7. ChatGPT Dots — 여우

| 항목 | 내용 | 신뢰도 | 출처 |
|---|---|---|---|
| 제품 | 장기 목표·모니터링, 활동 보기, 승인 기반. Plus/Pro/Business 전 세계(2026-12-02) | H | openai.com/index/bringing-dots-to-more-people-in-chatgpt |
| 접근 경로 | ChatGPT, Slack, 음성, 문자(일부) | H | 同 |
| 개발자 API | 언급 없음. 일반 OpenAI API는 Dots API가 아님(spec §5.4) | H | 同 |

**결정:** `manual`. 기존 여우 프로필 등록, ChatGPT 공유 링크 import, 마지막 동기화 시각 표시.

## 8. 추가 후보 (이번 범위 밖, 기록만)

- Gemini CLI, Ollama, Muse Code: spec §5.5. 설치 확인 후 별도 provider로.
- CodexBar CLI(`codexbar --json --provider ... --source cli|oauth`): 사용자가 이미 설치했을 때만 읽기 전용 옵션. `--source web`(브라우저 쿠키 재사용)은 **사용하지 않음**.

## 9. 이번에 읽지 못한 것

- github.com/xiangking/agent-pet: fetch 서비스 한도로 두 번 실패 → 라이선스·atlas 규격 미확인.
- github.com/BloopAI/vibe-kanban getting-started: 같은 이유로 미확인(라이선스는 2차 출처).
- ~~Codex app-server 문서의 rateLimits/tokenUsage/approval 절~~ → 2026-12-29 Mac schema로 확정 완료.
- ~~AGY `usage --json` 필드명~~ → 2026-12-29 Mac 출력으로 고정 완료.
