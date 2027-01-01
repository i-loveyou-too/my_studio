# ADR-0005 Muse / Pickle / Dots는 manual 우선

- 상태: 채택
- 결정: 외부에서 상태 조회·지시하는 공식 인터페이스가 확인되지 않아 manual 어댑터로 구현: 브리프 생성·복사, 결과(링크/파일/메모) import, 사용자가 상태 갱신, `last_user_sync_at` 표시, 캐릭터 상태는 `MANUAL`(작업 중인 것처럼 애니메이션하지 않음).
- 확장 후보(보류): Muse가 이미 쓰는 GitHub/Notion 커넥터에 결과를 쓰게 하고 Studio가 읽기 전용 import. Muse custom connector용 공개 HTTPS MCP는 공개 노출이 필요해 보안 검토·사용자 승인 전 보류.
