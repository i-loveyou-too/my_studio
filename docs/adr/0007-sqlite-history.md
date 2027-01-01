# ADR 0007 — 대화 기록은 Mac 안 SQLite 파일에 (2026-12-29)

## 결정
- 계획의 C5는 PostgreSQL이었지만, 혼자 쓰는 Mac 앱이라 **SQLite 한 파일**(`~/.nyang-studio/data/live/nyang.db`)로 바꾼다. 설치할 서버가 없고, 백업이 파일 복사다.
- 표: 엔티티(projects, conversations, messages, attachments, runs, meetings, handoffs, notifications, imports, worktrees)는 pydantic 모델을 JSON(`body`)으로 + 부모 id·순서 칼럼. 모델에 필드가 늘어도 마이그레이션이 필요 없다.
- 안전 때문에 재시작 뒤에도 남아야 하는 것은 따로: 쓴 표 id(`tickets_used`), 누른 동작 id와 지문(`user_actions`), 브라우저 연결(`ui_sessions`, `pairing_codes`), 에이전트 연결(`agent_tokens`, `agent_tasks`, `agent_events`).
- 마이그레이션: `chat/storage.py`의 순서 목록, `PRAGMA user_version`. 적용된 항목은 고치지 않고 새로 덧붙인다.
- 파일 권한 0600, 폴더 0700, WAL 모드(에이전트 연결 서버가 같은 파일을 따로 읽고 씀).
- 백업: 서버 시작 때 마지막 백업이 하루 넘었으면 1개(타이머 없음), 설정의 "지금 백업", `python -m nyang_studio backup`. 최근 14개 보관. 복구는 서버를 멈추고 `restore`.
- 재시작하면 진행 중이던 대화는 "알 수 없음 → 중단"으로 바꾸고 안내 문구를 남긴다. 저절로 다시 보내지 않는다.
- demo 작업실은 파일에 저장하지 않는다.
