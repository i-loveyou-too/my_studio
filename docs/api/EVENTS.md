# 이벤트·상태·실시간 계약 (v0, spec §8 · §13)

정식 스키마: `packages/contracts/openapi.json`, `packages/contracts/schema/*.schema.json` (`scripts/export_contracts.py`로 생성, 손으로 고치지 않음).

## 공통 이벤트 봉투 `StudioEvent`
`event_id, source, source_version, workspace_id, runner_id, provider, provider_account_id, provider_session_ref, task_id, provider_sequence, observed_at, ingested_at, type, quality, payload, sensitivity, origin`

- `payload`에는 메타데이터만: tool_category, tool_name, item_id, status, 토큰 수 등. 프롬프트·도구 입력/출력·transcript는 어댑터에서 버린다.
- `origin=fixture`는 `demo` 워크스페이스에만 들어간다. `live`에 넣으면 422 `origin_workspace_mismatch`.

## 이벤트 타입
session.discovered/started/ended · turn.started/completed/interrupted · tool.started/completed · subagent.linked · approval.requested/resolved · input.requested · context.updated · quota.updated · connection.lost/restored · run.checkpointed/failed/completed · artifact.added · handoff.accepted · review.verdict · manual.status_set

## 세션 상태 (business) + overlay (연결)
- state: UNKNOWN, IDLE, ACTIVE(근거 없는 바쁨), THINKING(공급자 근거 있을 때만), WORKING, READING, TESTING, REVIEWING, WAITING_APPROVAL, WAITING_INPUT, LIMIT_PAUSED, FAILED, COMPLETED, MANUAL
- 고정(sticky): WAITING_APPROVAL / WAITING_INPUT / FAILED / LIMIT_PAUSED는 도구 이벤트로 덮이지 않음.
- 동시 도구: 우선순위 TESTING > WORKING > REVIEWING > READING > ACTIVE, `active_tools` 개수 제공.
- overlay: ONLINE(60초 이내) / STALE(60초~15분) / OFFLINE(15분 초과 또는 끊김) / NOT_APPLICABLE(manual 친구)

### 애니메이션 매핑 제안 (프런트 참고)
| state | 모션 |
|---|---|
| IDLE | idle breathe/blink |
| ACTIVE | thinking(일반) |
| THINKING | thinking |
| WORKING | typing |
| READING | reading |
| TESTING | testing |
| REVIEWING | reviewing |
| WAITING_APPROVAL | waiting-user + 고정 말풍선·승인 배지 |
| WAITING_INPUT | waiting-user |
| LIMIT_PAUSED | 휴게실 이동 + rest |
| FAILED | failed |
| COMPLETED | happy (한 번) → idle |
| MANUAL | 자리 앉기 + "외부 서비스 · 자동 상태 조회 미지원" 라벨 (작업 모션 금지) |
| overlay OFFLINE | 회색 연결 아이콘 + 마지막 관측 시각 |

## 한도 `QuotaWindow` (계정 단위, 세션 단위 아님)
`provider, provider_account_id, model_group(받은 그대로), bucket_id, label, window_minutes, unit(percent|count|usd|unknown), used_pct, remaining_pct, remaining_count, limit_count, resets_at, observed_at, source, quality, error_code`
- 값이 없으면 숫자 대신 `quality=unavailable` + `error_code`. 0/100 채우기 금지.
- 15분 지나거나 resets_at이 지나면 `stale`.
- `/api/v1/quotas/current`는 공급자마다 `status: ok | unavailable | manual`과 `reason`을 준다.

## 실시간
- `GET /api/v1/events?cursor=N&limit=M` → `{events, next_cursor}` (폴링·재동기화)
- `GET /api/v1/events/stream?cursor=N` (SSE) → `id: <cursor>`, `event: studio`, `data: StudioEvent`. 15초마다 `: heartbeat`. 재연결 시 마지막 `id`를 cursor로 보내고, 빈틈이 의심되면 `/workspace/snapshot`으로 다시 맞춘다.
- Runner → 서버: 지금은 개발용 `POST /api/v1/runner/ingest` (`X-Runner-Token`, `runner_stream`+`runner_seq`로 재전송 배치 무시). 실제는 `WS /runner/connect`(페어링·서명 명령) — Mac 단계.

## 에러 봉투
`{"error": {"code", "message", "trace_id", "retryable"}}`
