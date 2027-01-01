# ADR 0008 — 사용자 지시 위조 막기 (2026-12-29)

"모델은 내가 직접 지시하거나 승인한 일에만"을 지키려면, 서버가 받은 요청이 정말 경림님 클릭인지 알아야 한다.

| 위협 | 막는 방법 | 테스트 |
|---|---|---|
| 다른 웹사이트가 브라우저로 127.0.0.1에 요청(CSRF) | 쓰기 요청에 다른 출처 Origin·`Sec-Fetch-Site: cross-site`면 거부. live는 연결된 세션 쿠키(SameSite=Strict, HttpOnly) **와** `X-Nyang-CSRF` 헤더가 둘 다 있어야 함. CORS를 열지 않아 다른 사이트는 이 값을 읽을 수 없음 | `test_cross_site_and_dns_rebinding_refused`, `test_live_needs_pairing_and_csrf` |
| DNS 리바인딩(evil.example → 127.0.0.1) | Host 헤더가 127.0.0.1·localhost·::1이 아니면 421 | 같음 |
| Mac의 다른 프로그램·다른 사용자 계정이 API 호출 | 세션이 없으면 401. 세션은 `python -m nyang_studio pair`가 0600 DB에 만든 1회용 코드(10분, 5번 틀리면 폐기)로만 생김 | `test_pairing_code_is_single_use_and_guessing_burns_it` |
| 같은 클릭 재전송·다른 내용으로 재사용 | `X-Nyang-User-Action` id마다 요청 지문(메서드·경로·본문 해시)을 저장. 같은 id+같은 본문 → 첫 결과만 돌려줌(새 호출 없음). 같은 id+다른 본문 → 409. 모델 표는 서버(SQLite)와 Mac(파일)에서 각각 1회용 | `test_action_id_cannot_be_reused…`, `test_ticket_ids_stay_used_across_restart` |
| 화면 버그로 자동 반복 클릭 | 세션당 모델 비용 동작 1분 20회 제한(429). 화면 클라이언트 `act()`는 진짜 클릭 이벤트(`isTrusted`)만 받음 | `test_runaway_clicks_are_capped`, `test_chat_client.mjs` |
| 가짜 Runner 결과 | Runner 경로는 Runner 토큰 필요. 결과가 와도 새 호출을 만드는 코드가 없음(정적 테스트) | `test_runner_routes_need_token_not_session`, 정적 테스트 |
| AI 답이나 피클 결과 속 "명령" | 글자로만 보여 줌. 답을 받아 다음 프롬프트를 보내는 코드 경로가 없음 | `test_static_*` |

못 막는 것(정직하게): **경림님 계정으로 도는 악성 프로그램**은 0600 파일도 읽을 수 있다. 그건 로컬 서버가 막을 수 없는 범위라, 토큰·DB·데이터 폴더를 본인만 읽게 두고 모르는 프로그램을 설치하지 않는 것이 방어다.

화면 쪽: 화면을 작업실 서버가 직접 내보내야(같은 출처) 쿠키와 CSRF가 동작한다. `NYANG_UI_DIR`에 화면 폴더를 두면 `/`에서 열린다.
