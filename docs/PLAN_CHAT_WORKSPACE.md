# 냥's 작업실 → AI 통합 업무 공간 — 단계별 개발 계획 (2026-12-29)

## 지키는 원칙 (사용자 말 그대로)
1. **내가 직접 지시하거나 승인한 작업만 모델을 호출한다.** 자동 인사·자동 회의·자동 요약·테스트용 프롬프트·백그라운드 AI 호출 금지.
2. 상태 조회와 캐릭터 움직임은 모델 호출 없이.
3. 피클·뮤즈·Dots는 실제 지원되는 경로만. 가짜 구현 금지.
4. 기존 흰색·연분홍 디자인과 캐릭터 스프라이트 기능 유지.
5. 기존 구독 계정 우선 (Codex=ChatGPT 로그인, Claude Code=claude.ai Pro, Antigravity=Google OAuth). API 과금은 기본 꺼짐.

### 1번을 코드로 지키는 방법 (C1에서 구현·테스트 완료)
- 화면이 클릭마다 `X-Nyang-User-Action` 헤더를 붙인다 → 서버가 `UserAction(origin="user_request")`을 만든다. 다른 코드는 이걸 만들 방법이 없다(타입이 `user_request`만 허용).
- 모델을 부르는 명령(새 턴·추가 지시·승인 답)은 `ModelCallGate`가 그 클릭에 묶인 **1회용 표**를 발급해야 생긴다: 명령 종류·대화·내용 해시·2분 만료·HMAC 서명.
- Mac의 실행기(`runner/nyang_runner/executor.py`)가 표를 **다시 검사**한다: 서명(Runner 토큰), 만료, 사용 이력(디스크에 저장), 내용 해시, 허용된 메서드·플래그만. 하나라도 어긋나면 실행 안 함.
- 답이 들어와도 다음 프롬프트를 보내는 코드 경로가 없다(정적 테스트로 확인). 회의는 사용자가 지정한 AI만, 전달도 사용자 클릭으로만.
- live 기본값: 모델 호출 꺼짐. 설정에서 사용자가 켠다. 비상 정지 버튼.
- 서버에 타이머·백그라운드 작업 없음(정적 테스트). 폴링은 무료 읽기만(Runner).

## 이미 있는 것 (재사용, 중복 없음)
| 모듈 | 하는 일 | 채팅에서 재사용 |
|---|---|---|
| `adapters/*` | 관찰용 정규화(메타데이터만) | 캐릭터 상태·세션 목록. 채팅 본문은 `chat/stream.py`가 따로 처리 |
| `domain/state_machine.py` | 이벤트→상태→모션 | 채팅 이벤트도 같은 상태 이름으로 캐릭터 움직임 |
| `store.py`, `/workspace/snapshot`, SSE `/events/stream` | 관찰 스냅샷 | 그대로. 채팅은 대화별 SSE를 추가 |
| `budget/guard.py` | API 예산 | API 과금 친구가 생길 때 표 발급 전에 예약 (지금은 구독만) |
| `policy.py` | 실행 기본 꺼짐 | 관찰 쪽 dispatch 차단 유지. 채팅은 gate로 |
| `runner/*` (spool, forwarder, codex_bridge, pollers, hook_server, probe) | 무료 관찰 | 그대로. 채팅 실행은 `executor.py` 하나에만 |
| 시안(`nyang-studio-prototype`) | 흰색·연분홍 화면, 스프라이트 | 채팅 서랍·회의실 화면을 여기에 추가 (디자인 작업 담당) |

## 단계

### C1 — 채팅·실행 서버 (클라우드, ✅ 완료 2026-12-29)
- `chat/models.py` 프로젝트·대화·메시지·첨부·실행·회의·인수인계·UserAction
- `chat/gate.py` 1회용 표 / `chat/drivers.py` 서비스별 명령(실제 스키마·도움말 기준) / `chat/stream.py` 스트리밍 정규화 / `chat/service.py` / `api/chat_routes.py` / `chat/fake_runner.py`(demo 전용)
- 기능: 스트리밍 답변, 새 세션·이어하기, 프로젝트·작업 폴더(등록 폴더 밖 거부), 이미지·파일 첨부, 추가 지시·중단·승인, 진행 계획·diff·결과, 모델·추론 강도(지원하는 곳만), 회의실, 인수인계·검수 요청, 프로젝트별 기록
- `runner/nyang_runner/executor.py` 표 검사 실행기 + `--chat` 모드
- 테스트: 채팅 16 + 실행기 4 + 기존 = 87개

### C2 — Mac에서 실제 연결 (Mac, 사용자 동의 필요)
1. 서버·Runner를 같은 토큰으로 실행(`MAC_HANDOFF.md` C2). Runner는 `--chat`으로.
2. 사용자가 설정에서 "모델 호출 켜기".
3. **확인은 사용자의 첫 실제 지시로** 한다(테스트용 프롬프트 없음). 처음 들어온 실제 응답을 `docs/evidence/`에 남기고 필드가 다르면 `chat/stream.py` 수정.
4. 확인할 것: Codex `thread/start`·`turn/start` 응답 모양, 승인 요청·응답, `turn/steer`; Claude `--input-format stream-json` 여러 메시지·SIGINT 동작; agy `acp` session/new·prompt·cancel·request_permission.
5. 미확인 항목(지금은 막아 둠): Claude print 모드 승인(→ `--permission-prompt-tool` 검토), Antigravity ACP 모델·추론 강도 선택.

### C3 — 화면: 캐릭터 클릭 채팅 서랍 (디자인 작업, 이 계약 사용) — 서버 쪽 ✅ 계약 v2·`nyang-chat-client.js`
- 캐릭터 클릭 → 오른쪽 서랍: 대화 목록/새 대화, 프로젝트·폴더, 모델·추론 강도(지원 시), 입력창+첨부, 스트리밍 답, 도구·계획·diff·승인 카드, 추가 지시·중단 버튼.
- 모든 보내기 버튼은 클릭마다 새 `X-Nyang-User-Action`. 자동 호출 코드 금지(화면 쪽 테스트에 포함 권장).
- 상단에 "모델 호출 켜짐/꺼짐"과 비상 정지. Muse·Dots·Pickle은 Crosswalk 연결 전엔 브리프 복사 화면.
- Crosswalk로 보낼 때 "외부 서비스로 나가요 · 학생 정보 금지" 안내.

### C4 — 회의실·인수인계 화면 (디자인 작업) — 서버 쪽 ✅ (C1에서 완료, 클라이언트 act()로 클릭만)
- 회의실 방에 참여 캐릭터 이동, 받는 사람 고르기, "이 답을 ○○에게 전달" 버튼, 인수인계 패키지 미리보기 → 보내기.

### C5 — 저장소·기록 ✅ 2026-12-29
- PostgreSQL 대신 Mac 안 SQLite 한 파일(ADR 0007): 마이그레이션, 백업 14개, 복구, 내보내기·삭제, 재시작 후 기록 유지, 쓴 표·동작 id 영구 보관.
- 사용자 지시 위조 막기(ADR 0008): 브라우저 연결 코드, CSRF, 출처·Host 검사, 동작 id 지문, 연속 클릭 제한.
- 알림: 작업 끝·실패·승인 필요 → 화면 배지 + Mac 배너(Runner `--notify`). 모델 호출 없음.
- 기존 대화 가져오기: Codex `thread/read`, Claude Code 기록 파일(옵트인), Antigravity 목록 원문, 내보내기 파일·붙여넣기.
- Mac 자동 실행: `deploy/macos/` launchd 설정 + 설치·제거 스크립트.

### C6 — 안전한 수정 작업 ✅ 클라우드 부분 2026-12-29 (Mac에서 실제 저장소로 확인 남음)
- 대화별 git worktree(`~/.nyang-studio/worktrees/<8자>`, 브랜치 `nyang/<8자>`, base SHA 고정), diff 보기, 정리(변경 남으면 git이 거부). 합치기·push는 화면이 하지 않고 명령만 보여 줌.

### C7 — Crosswalk·피클 연결 (사용자가 원할 때) — 코드 ✅, 계정·키·터널은 사용자 단계(`docs/USER_STEPS.md`)
- 피클: 작업실 자체 에이전트 연결 서버(ADR 0009, REST+MCP, 기본 꺼짐). 바깥에서 피클을 바로 깨우는 방법은 없음.
- 사용자가 계정·키·비공개 board를 만들면(`docs/research/CROSSWALK_2026-12-29.md`), 도라미·햄토리(Muse)부터. Dots는 비공개 board+구독 방식만, Pickle은 동작 확인 후.
- 상태·한도 조회는 여전히 없음.

### C8 — 냥핸드 서버 배포 ✅ 코드 2026-12-29 (실제 배포는 경림님 승인 후)
- 화면·FastAPI·PostgreSQL·Crosswalk·피클 agent link는 서버, Mac은 Runner만(ADR 0010). Docker Compose `nyang-studio` 독립 스택, 비밀번호 로그인, HTTPS 프록시 뒤, 비밀값 AES 암호화, pg_dump 백업. `docs/USER_STEPS.md` S·M절.

## Mac이 꼭 필요한 것
C2 전부(실제 프로세스), Python 3.11 준비, Crosswalk 키·피클 터널, worktree 실제 확인. 사용자 단계 전체는 `docs/USER_STEPS.md`.
