# ADR-0006 Runner 경계와 이벤트 전달

- 상태: 채택
- 결정: Mac의 Studio Runner가 공급자 프로세스·hook 수신·정규화를 맡고 서버에는 outbound WS로만 연결. 서버는 typed command(dispatch/interrupt/approve 등)만 보내고 임의 shell 금지. Claude hook은 `http` 타입으로 `127.0.0.1` Runner 포트에 POST, 토큰 헤더 검증.
- 이벤트는 at-least-once: event_id unique, (provider_account, session_ref, provider_sequence) 중복·역순 무시. 끊김 후 snapshot 재동기화.
- 이번 클라우드 뼈대에서는 Runner를 인-프로세스 어댑터 + fixture replay로 대체. 실제 Runner 프로세스는 Mac 단계.
