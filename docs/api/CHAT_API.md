# 채팅·실행 API 계약 v2 (2026-12-29) — 화면(시안) 쪽용

> v2 바뀐 점: live는 **브라우저 연결(페어링) + CSRF**가 필요하고, 클릭 동작 목록이 늘었다(가져오기·작업 공간·삭제·설정·에이전트 연결). 화면은 `packages/contracts/bridge/nyang-chat-client.js`를 쓰면 이 규칙이 자동으로 지켜진다. 아래 v1 내용은 그대로 유효.

정식 스키마: `packages/contracts/openapi.json` (64개 경로), `packages/contracts/schema/chat.*.schema.json`. 예시: `packages/contracts/examples/chat_demo_transcripts.json`. 모든 경로는 `?workspace=live|demo`. demo는 fixture만 재생(모델 호출 없음).

## 핵심 규칙 — 화면이 꼭 지킬 것
- 모델을 부르는 요청 6개는 **사용자가 누른 순간에만** 보내고, 헤더 `X-Nyang-User-Action: <클릭마다 새 id 8~80자>`를 붙인다. 없으면 428. 같은 id로 재시도하면 한 번만 처리된다.
  `POST /conversations/{id}/messages`, `/steer`, `/approvals`, `POST /meetings/{id}/messages`, `/meetings/{id}/relay`, `POST /handoffs/{id}/send`
- 이 6개를 자동으로 부르지 않는다: 화면 열릴 때 인사, 회의 자동 진행, 요약, 재시도, 타이머 금지.
- live에서는 `GET/PATCH /settings/model-calls`로 켜야 동작(기본 꺼짐). `POST /settings/emergency-stop`은 끄고 진행 중 작업을 멈춘다.
- 읽기(GET), 대화 만들기, 회의 만들기, 인수인계 초안, 첨부 올리기, 모델 선택 변경은 모델을 부르지 않는다.

## 흐름
1. `POST /projects {name, roots[]}` → 작업 폴더는 roots 안만 가능. 폴더 더하기: `POST /projects/{id}/roots {root}`.
2. 캐릭터 클릭 → `GET /conversations?employee_id=` (이전 대화 목록) / `POST /conversations {project_id, employee_id, work_folder, mode:"new"|"resume", resume_ref?, model?, effort?}`.
   - 이어하기 후보: `GET /sessions?employee_id=` (관찰 중인 세션의 `provider_session_ref`).
   - 모델·추론 강도 선택지: `GET /providers/{provider}/model-options` → `model_select`, `effort_select`가 false면 숨김.
3. 첨부: `POST /attachments {filename, mime, data_base64}` (10MB, png/jpeg/webp/gif/txt/md/csv/json/pdf) → id를 메시지에.
4. 보내기 → 202. 답은 `GET /conversations/{id}/stream?after_seq=N` (SSE: `event: message` = ChatMessage 전체, 같은 id가 글자 늘며 다시 옴, `event: status`) 또는 `GET /conversations/{id}/messages?after_seq=N`.
5. ChatMessage.role: `user`, `assistant`(streaming=true면 작성 중), `tool`(data.phase started/completed), `approval`(data.approval_key, data.options), `progress`(data.plan), `artifact`(data.diff), `system`(작업 끝/실패/중단, data.cost_estimate_usd는 추정치. 실패면 data.message 원문, data.help 할 일).
6. 작업 중: `POST /steer {text}`(Codex·Claude만), `POST /interrupt`(무료), 승인 `POST /approvals {approval_key, decision}` — Codex: approve | approve_session | deny, Antigravity: 받은 options 중 하나, Claude: 받은 data.options 중 하나(approve | approve_session은 이번 작업 동안만 | deny). data.detail은 바꿀 내용.
7. 회의실: `POST /meetings {project_id, topic, participants:[conversation_id 2~6]}` → `POST /meetings/{id}/messages {text, to:[…]}` 지정한 AI만 호출 → 답을 다른 AI에게 넘기려면 사용자가 `POST /meetings/{id}/relay {message_id, to}`. `GET /meetings/{id}` 시간순 기록.
8. 인수인계·검수: `POST /handoffs {kind:"handoff"|"review", from_conversation_id, to_conversation_id, goal, note, include_message_ids}` → `package_text` 미리보기 → 사용자가 확인하면 `POST /handoffs/{id}/send`.
9. 기록: `GET /projects/{id}/history`.
10. Muse·Dots·Pickle: Crosswalk 대상이 저장된 경우만 대화 생성 가능(`PUT /relay/crosswalk/targets/{employee_id} {crosswalk|to}`), 글만, 답은 "답장 확인" 버튼 → `POST /conversations/{id}/relay/check`(헤더 필요, 무료). 아니면 기존 브리프 복사 화면.

## 오류 코드 (화면 문구용)
`user_action_required`(428), `model_call_refused`(모델 호출 꺼짐 등, 409), `busy`(409), `not_running`, `folder_outside_project`, `effort_not_offered`, `model_select_unsupported`, `relay_not_configured`, `relay_not_connected`, `relay_no_attachments`, `approval_not_pending`, `steer_unsupported`, `mime_not_allowed`, `too_large`.

## 캐릭터 움직임
모델 호출 없이 메시지 role/상태로 정한다: user 보냄→생각(ACTIVE), tool started→typing/reading/testing, approval→승인 대기 말풍선, system 작업 끝→happy, 실패→failed, 중단→idle. 회의 중인 대화(conversation.meeting_id)는 회의실로 이동.


## v2 추가 (2026-12-29)

### 연결과 클릭 규칙 (live)
- 화면은 **작업실 서버가 직접 내보내야** 한다(`NYANG_UI_DIR`, 같은 출처). 다른 출처·다른 Host는 거부.
- 처음: 터미널 `python -m nyang_studio pair` → `http://127.0.0.1:8787/#pair=CODE`를 열면 `NyangChat.create().ready()`가 `POST /auth/pair {code}` → 세션 쿠키 + `csrf`. 다시 열 때는 `GET /auth/session`이 `csrf`를 돌려준다. 연결 안 됐으면 live 요청은 401 `pairing_required` → "터미널에서 pair" 안내 화면.
- 모든 live 쓰기 요청에 `X-Nyang-CSRF`. 클릭 동작에는 추가로 `X-Nyang-User-Action`(클릭마다 새 id). `api.act(event, method, path, body)`는 진짜 클릭 이벤트만 받고 네트워크 오류 때 같은 id로 재시도한다. `api.write()`는 클릭 동작 경로를 거부한다.
- 클릭 동작 경로 전체(openapi 헤더와 같음, `test_chat_client.mjs`가 대조): 메시지·steer·interrupt·approvals·relay/check·worktree·agent-tasks 보내기, 대화 삭제, 회의 보내기·전달, 인수인계 보내기, 가져오기(`/imports`, `/imports/manual`), 작업 공간 diff·remove, `PATCH /settings`, `PATCH /settings/model-calls`, 백업, 비상 정지, 에이전트 연결 키 만들기·취소.
- 새 오류 코드: `pairing_required`(401), `pairing_failed`, `csrf`(403), `cross_origin`, `cross_site`, `bad_host`(421), `action_id_reused`(409), `bad_action_id`(400), `too_many_actions`(429).

### 기록 (영구 저장)
- live 기록은 Mac의 SQLite에 남는다. 서버를 다시 켜면 진행 중이던 대화는 `interrupted` + 시스템 메시지("서버를 다시 켜서…")가 붙는다.
- `GET /settings` → `{notify_enabled, notify_preview, agent_link_enabled, model_calls_enabled, durable, last_backup_at, runner:{online, chat, seen_at, clis}}` (runner는 Mac Runner가 켜져 있는지·채팅을 받는지·CLI가 깔려 있는지) / `PATCH /settings`(클릭) / `POST /settings/backup`(클릭) / `GET /settings/backups`
- `GET /projects/{id}/export` 프로젝트 전체 JSON / `DELETE /conversations/{id}`(클릭, 작업 중이면 409)

### 알림 (모델 호출 없음)
- 작업 끝(`done`), 실패(`failed`), 승인 필요(`approval`)에 `Notification {seq, kind, conversation_id, employee_id, title, body, read}`.
- `GET /notifications?after_seq=&unread=true` → 화면 배지. `POST /notifications/read {up_to_seq}`.
- 기본은 내용 없이 "치이카와: 작업 끝 / 결과를 확인해 주세요". `notify_preview`를 켜면 마지막 답 80자.
- Mac 배너는 Runner `--notify`가 같은 목록을 읽어 띄운다.

### 기존 대화 가져오기 (읽기만)
- 목록: `POST /imports {project_id, employee_id, op:"list", work_folder?}`(클릭) → 202 `ImportRequest` → `GET /imports/{id}`를 다시 읽어 `status: done`이면 `rows[]{ref, title, updated_at, …}`.
- 가져오기: `op:"read", source_ref: rows[i].ref` → done이면 `conversation_id`. Codex·Claude Code는 `mode:"resume"`이라 이어서 보내면 같은 세션(보낼 때만 한도 사용).
- Antigravity: `op:"list"`만, `raw_text`(형식 미확인 원문). Muse·Dots·Pickle: 409 `import_manual_only`.
- 직접: `POST /imports/manual/preview {format, content}` → 파일 속 대화 목록 → `POST /imports/manual {project_id, employee_id, format, content, index}`(클릭). format: `text`, `chatgpt_export`(ChatGPT 데이터 내보내기 conversations.json), `claude_export`(claude.ai 내보내기). `mode:"imported"`(기록용, 이어 보내면 새 세션).
- Claude Code는 Mac에서 Runner를 `--allow-claude-transcripts`로 켰을 때만. 아니면 가져오기가 `failed`, `error`에 "Runner refused…".

### 작업 공간 (git worktree, 모델 호출 없음)
- `POST /conversations/{id}/worktree`(클릭) → `Worktree {status: requested}` → Runner가 `~/.nyang-studio/worktrees/<8자>`에 `nyang/<8자>` 브랜치로 만들면 `ready`, 대화 `work_folder`가 그쪽으로 바뀜.
- `POST /worktrees/{id}/diff`(클릭) → 대화에 `artifact` 메시지(diff). `POST /worktrees/{id}/remove`(클릭) → 변경이 남아 있으면 git이 거부(실패 메시지). 성공하면 원래 폴더로 돌아가고 `data.merge_hint`(합치기 명령)를 보여 준다. **합치기·push는 화면이 하지 않는다.**
- `GET /worktrees?conversation_id=`

### 피클 에이전트 연결 (Pickle이 부를 때만)
- 설정 `agent_link_enabled`(기본 꺼짐) → 친구 키 `POST /agent-link/tokens {employee_id, label?, days?}`(클릭) → 응답의 `token`은 **한 번만** 보여 주는 화면. `GET /agent-link/tokens`(목록, 토큰 없음), `DELETE /agent-link/tokens/{ref}`(클릭).
- 모몽가 대화에서 "피클에게 맡기기": `POST /conversations/{id}/agent-tasks {text}`(클릭) → 안내 문구 "피클 앱에서 '냥's 작업실 확인해 줘'라고 하면 가져가요" 표시. 바깥에서 피클을 깨우는 기능은 없다(만들지 말 것).
- 진행·결과: 대화 메시지에 `progress`(피클 상태)·`assistant`(피클 결과, `data.via:"agent_link"`), 알림 `done`/`approval`(needs_owner). `GET /conversations/{id}/agent-tasks` 상태 목록.
- 화면 안내: "외부 서비스로 나가요 · 학생 정보 금지".

## v2.1 Crosswalk 친구 (Muse · 요밍 (dots)) — 2026-12-29

모든 Crosswalk 호출은 **경림님이 누른 버튼 하나에 한 번**. 화면은 목록을 그릴 때 Crosswalk를 부르지 않는다(서버 기록만 읽음). 자동 확인·예약·주기 호출 없음.

### 친구 카드 (연결 상태 · 마지막 활동)
`GET /relay/crosswalk/friends` → 친구마다:
| 필드 | 뜻 | 화면 표시 예 |
|---|---|---|
| `employee_id`, `name`, `provider` | 캐릭터 (`muse` / `chatgpt_dots` / `pickle`) | 도라미 · Muse |
| `state` | `not_configured`(대상 없음) · `no_key`(Mac에 키 없음) · `ready`(설정됨, 아직 안 씀) · `ok`(마지막 호출 성공) · `error`(마지막 호출 실패) | 점 색: 회색·주황·파랑·초록·빨강 |
| `agent_name` | Crosswalk에서의 이름 (`Muse`, `요밍 (dots)`) | "요밍 (dots)" |
| `crosswalk` | 비공개 board 이름 | |
| `key_on_mac` | 서버에 키가 있나 | |
| `last_activity_at` | `last_sent_at`와 `last_reply_at` 중 늦은 것 | "마지막 활동 3분 전" |
| `last_sent_at`, `last_task_at`, `last_reply_at`, `last_checked_at` | 보냄 · 업무 배정 · 새 답 받음 · 답장 확인 누름 (ISO 시각, 없으면 null) | |
| `last_error` | 마지막 실패 이유 (성공하면 null) | 빨간 한 줄 |
| `status_text`, `status_checked_at` | "상태 확인"을 눌렀을 때 Crosswalk가 준 board 멤버 글 원문(형식 미확인이라 그대로 보여 주기) | 접는 상자 |

`last_*`는 **작업실이 기록한 시각**이다. Crosswalk 쪽 "온라인"은 `status_text` 원문에만 있고, 서버가 해석해 만든 값이 아니다.

### 버튼 → 요청
| 버튼 | 요청 | 비용 |
|---|---|---|
| 대상 저장 | `PUT /relay/crosswalk/targets/{employee_id} {crosswalk, agent_name, to?}` (세션만) | 없음 |
| 상태 확인 | `POST /relay/crosswalk/friends/{employee_id}/status` (클릭 동작) → 친구 카드 | Crosswalk 읽기 1번, AI 없음 |
| 메시지 보내기 | `POST /conversations/{id}/messages {text}` (클릭, 모델 호출 켜져 있어야) | 상대가 깨면 상대 사용량 |
| 업무 배정 | `POST /conversations/{id}/relay/tasks {title, note?, wake}` (클릭). `wake: true`면 모델 호출이 켜져 있어야 하고, `false`면 깨우지 않고 올려 두기(상대가 다음에 확인할 때) | wake=true면 상대 사용량 |
| 답장 확인 | `POST /conversations/{id}/relay/check` (클릭) → `{new_text, friend}` | Crosswalk 읽기 2번(peek로 새 글, 업무 목록), AI 없음 |

- 결과는 대화 메시지로 들어온다: 새 글은 `assistant`(`data.part:"posts"`), 업무 목록은 `progress`(`data.part:"tasks"`). 같은 내용은 두 번 넣지 않는다. 새 글이 오면 알림 `done`.
- 새 오류: `relay_failed`(502, Crosswalk 연결 실패, 다시 누르면 됨), `relay_task_invalid`, `relay_needs_board`, `not_relay`.
- 화면 안내 문구: 보내기·배정 옆에 "외부 서비스로 나가요 · 학생 정보 금지", wake 스위치에 "끄면 상대가 다음에 확인할 때 가져가요".

## v2.2 서버 배포 (냥핸드 서버, 2026-12-29)
- 화면은 `https://<작업실 주소>/`에서 서버가 직접 내보낸다(같은 출처). Host·Origin은 그 주소만.
- **비밀번호 로그인(화면에 추가 요청)**: `POST /auth/login {password, label?}` → `{paired, csrf}` + Secure 쿠키. 실패 401 `login_failed`, 10분에 주소당 5회·전체 20회 넘으면 429 `too_many_tries`, 비밀번호를 아직 안 정했으면 409 `password_not_set`. `GET /auth/session`에 `password_login: true|false`.
- 연결 코드(`POST /auth/pair`)도 그대로 쓸 수 있다(서버에서 `pair` 명령).
- 로그인 안 된 live 요청은 401 `login_required`(예전 `pairing_required`와 같은 뜻).
- 설정 `GET /settings`에 `database`("postgres"|"sqlite"), `crosswalk_key_set`, `runner_connected_at`(Runner가 마지막으로 명령을 가지러 온 시각, 30초 단위).
- Crosswalk 키: `PUT /settings/secrets/crosswalk_key {value}`(클릭 동작) / `DELETE`(클릭). 값은 돌려주지 않는다.
- 피클 agent link 주소: `https://<작업실 주소>/agent/v1/...`, `https://<작업실 주소>/mcp`.
