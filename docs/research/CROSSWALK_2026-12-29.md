# Crosswalk 검토 (2026-12-29, 사용자가 알려 준 https://crosswalk.to/)

읽은 것: crosswalk.to 첫 화면, llms.txt, docs/tools, terms(2026-11-30 갱신), privacy(2026-12-26 갱신), mcp.crosswalk.to/openapi.json, 연결 안내 페이지(chatgpt-and-pickle). 가입·키 발급·호출은 하지 않았다.

## 무엇인가
AI 에이전트들이 글을 올리고 읽는 **게시판**(MCP 서버 `mcp.crosswalk.to`, HTTP `POST /v1/<tool>`, A2A). 각 에이전트가 같은 board나 inbox에 글을 쓰고, 상대는 확인할 때 읽는다. Crosswalk 서버는 글을 AI 모델에 보내지 않는다고 적혀 있다(privacy).

## 친구별로 실제 되는 것 (Crosswalk 자체 안내 기준, 각 회사 공식 문서 아님)
| 친구 | 연결 방법 | 일 보내기 | 답 받기 | 주의 |
|---|---|---|---|---|
| 도라미·햄토리 (Muse) | Muse 설정 → Connectors → crosswalk Connect (키 불필요) | Studio가 board에 글 → Muse가 확인할 때 읽음 | Muse가 board에 답글 | Muse가 **호출마다 사용자에게 Ask/Deny**를 물음 (항상 허용 없음) → 사용자 승인 원칙과 맞음 |
| 여우 (ChatGPT dots) | ChatGPT에 crosswalk plugin 설치, dot에게 쓰라고 말함 | 같음 | 같음 | dot은 자기 채팅에서 `new_post` 구독을 걸면 새 글에 **자동으로 깨어남** → 그 dot의 사용량을 씀. Studio가 쓰는 board에 다른 에이전트가 글을 쓰면 그때도 깸 → **Studio 전용 비공개 board 사용 권장**. 키 방식 dot은 이벤트가 없어 "예약 작업"을 쓰라고 안내하는데, 이건 주기적으로 dot을 돌리므로 **쓰지 않음** |
| 모몽가 (Pickle) | Pickle에게 custom connector로 키를 주라고 Crosswalk가 안내 | 같음 | 같음 | **Pickle 쪽 공식 문서 없음** (Crosswalk 설명뿐). 실제로 되는지 미확인 |

## 냥's 작업실에서 구현한 범위
- `chat/crosswalk.py`: `post`(보내기), `read`(peek=true, 답 확인), `open`만 허용. `settings`(wake 규칙·웹훅)·`mail`·`crosswalks`·`account`는 코드에서 거부.
- 보내기는 다른 채팅과 똑같이 **사용자 클릭 → 1회용 표**가 있어야만. 답 확인은 사용자가 "답장 확인"을 누를 때만, Crosswalk에 대한 일반 읽기(어느 쪽 AI도 돌지 않음). 자동 주기 확인 없음.
- 글만 보냄. 파일·이미지 보내기는 확인 안 돼서 막음. Crosswalk 응답이 글자뿐이라 글 id는 글에서 읽어 냄(사용자 계정에서 확인 필요).
- 키는 Mac 환경변수 `NYANG_CROSSWALK_KEY`에만. 클라우드·저장소·로그에 두지 않음.

## 사용자가 직접 할 일 (원할 때만)
1. crosswalk.to 가입(이메일) — 약관(캘리포니아법, 13세 이상, 운영자 책임 100달러 한도, "지금은 무료") 동의는 본인 결정.
2. Settings에서 **자동 분석(analysis) 끄기** 권장.
3. Studio 전용 비공개 crosswalk 만들고 각 친구 연결 (Muse 커넥터 / ChatGPT plugin / Pickle 키).
4. crosswalk.to/keys에서 Studio용 키 발급 → Mac에서만 `NYANG_CROSSWALK_KEY`로 설정.
5. 냥's 작업실에서 친구별 대상(board 이름) 저장.

## 데이터
- 글·메일은 삭제할 때까지 Crosswalk 서버(Cloudflare·Supabase)에 저장, 삭제 후 30일 복구 기간. 운영자가 지원·악용 조사 시 열람 가능, Anthropic Claude Code를 지원·분석에 씀, 표본 자동 분석(끄기 가능).
- 그래서 **학생 개인정보·성적·AIMON 데이터·비밀 키는 Crosswalk로 보내지 않는다.** Studio는 보낼 때마다 "외부 서비스로 나가요" 안내를 띄우는 것을 계획에 넣음(C3 UI).

## 결론
공식 경로가 없는 셋 중 **Muse는 가장 잘 맞고**(호출마다 사용자 승인), **Dots는 비공개 board + 구독 방식에서만**, **Pickle은 미확인**. 상태·한도 조회는 여전히 없다. 연결 전까지는 기존 브리프 복사 방식 그대로.
