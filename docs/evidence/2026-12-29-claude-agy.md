# 실기기 증거 — Claude Code · Antigravity (2026-12-29 06:10Z)

- 수집: `runner/probe/mac_probe.py` 두 번째 실행 (`20261229T061011Z`), 모델 턴 0
- 같은 실행의 Codex 결과는 05:59Z 실행과 값·스키마가 같음 (스키마 파일 350개 해시 동일) → Codex 고정 내용 변경 없음

## Claude Code `2.1.358`
| 항목 | 결과 |
|---|---|
| `claude auth status` | `loggedIn: true`, `authMethod: claude.ai`, `subscriptionType/planTier: pro`, `apiProvider: firstParty`, `loginExpiresAt` 2027-01-28 → billing_mode=subscription |
| `claude agents --json` | 행 1개. 키: pid, cwd, kind(`interactive`), startedAt(epoch ms), sessionId, name, status(`idle`) → 어댑터가 세션 목록으로 사용 (pid·name·cwd 전체 경로는 버림) |
| 한도 | 읽기 전용으로 한도를 주는 명령은 없음. Pro라서 statusline `rate_limits`가 첫 응답 뒤에 와야 정상 → 아직 관측 전 |
| hook 이벤트 | 아직 관측 전 — 사용자가 평소 작업 중 hook 설정으로 열면 저절로 기록 (MAC_HANDOFF B6, 추가 한도 0) |

capability: OBSERVE → device_verified (세션 목록). QUOTA·CONTEXT는 관측 전.

## Antigravity `agy 1.6.5`
| 항목 | 결과 |
|---|---|
| `agy login --status` | exit 0, Google OAuth 로그인 (이메일은 저장 안 함) |
| `agy usage --json` | print-mode 봉투: `status: SUCCESS`, `num_turns: 0`, `usage` 토큰 전부 0 → **모델 턴을 쓰지 않음 확인**. 한도는 `command.data.groups[].buckets[]` |
| 그룹 | "Gemini Models"(Gemini Neon/Carbon/Helium/Hydrogen, Orchestrator), "Claude and GPT models"(Claude Opus 5.5, Sonnet 5.5) |
| 버킷 | `{id: gemini-weekly|gemini-5h|3p-weekly|3p-5h, name, window: weekly|5h, remaining_fraction: 0~1, reset_time?: ISO}` — 관측 시 모두 1(=100%), 3p 버킷은 reset_time 없음 |
| 설명문 | "그룹 안의 모델은 주간 한도와 5시간 한도를 공유" → 한도는 계정+그룹 단위, 세션별 합산 금지 (기존 설계와 같음) |
| `agy acp --help` | `--stdio`(기본), `--process-per-session`, `--sandbox`, `--add-dir`, `--agent`, `--dangerously-skip-permissions`(Studio는 사용 안 함) 등 |

capability: QUOTA → device_verified. ACP 세션 관찰·지시는 관측 전 (모델 턴 필요).

## 점검 스크립트 개선
- 첫 실행에서 `name`을 전부 지우는 바람에 그룹 이름이 사라졌다. 같은 실행의 TSV 텍스트에서 복원했고, 스크립트는 이제 groups/buckets 안의 `name`만 남긴다.
- 대신 `orgId`, `storedLoginOrganizationUuid`, `sessionId`, `pid`, `accountId`, `userAgent`, 명령 인자 속 Mac 사용자 경로를 지우도록 고쳤다.
