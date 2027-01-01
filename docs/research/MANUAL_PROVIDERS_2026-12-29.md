# Pickle · Muse · ChatGPT Dots — 외부 연동 경로 재조사 (2026-12-29)

결론: **세 서비스 모두, 바깥 앱이 그 AI에게 일을 보내거나 상태·결과를 읽는 공식 경로가 없다.** 공개된 경로는 전부 "그 AI가 바깥 서비스를 부르는" 방향이다. 그래서 냥's 작업실에서 도라미·햄토리·모몽가·여우와의 채팅은 **만들지 않는다**(가짜 금지). 지금처럼 브리프 복사·결과 가져오기·상태 직접 기록을 유지한다.

| 서비스 | 공개된 연동 | 방향 | 냥's 작업실에서 쓸 수 있나 | 출처 (읽은 날) |
|---|---|---|---|---|
| Muse (Meta) | Connector Platform: 개발자가 MCP 엔드포인트(HTTPS) 또는 API URL+OpenAPI를 등록, Meta 심사. 개인은 Muse에게 MCP URL/OpenAPI를 주면 custom connector를 만들어 줌. Muse Code(터미널)는 `~/.config/muse/settings.json` mcpServers | Muse → 바깥 | 바깥에서 Muse 작업 읽기·보내기 **없음**. Studio가 공개 HTTPS MCP를 열면 Muse가 Studio를 "부를" 수는 있음(예: 결과 보고) → 공개 노출이 필요해 보안 검토·사용자 승인 전엔 안 함 | kleio.ai/article/muse-connector (2026-11-16 기준), parallel.ai 가이드, techcrunch 2026-09-23 |
| Pickle (Pickle, Inc., 피클) | 공개 API·MCP·웹훅·내보내기 없음. Gmail·Google Calendar·Naver Mail을 Pickle이 읽는 연동만. GitHub `pickle-com/credential-enclave`는 비밀번호 금고 코드(작업 API 아님). 2026-12-16 Poppy 설계 파트너 참여 | Pickle → 바깥 | 없음 | aiwiki.ai/wiki/pickle, braindetox.kr 리뷰(2026-12-25 갱신), Play 스토어 |
| ChatGPT Dots (OpenAI) | 별도 Dots API 없음. Plugin(=MCP 서버/skill)으로 dot이 바깥 API를 부름. Slack·Teams에서 메시지, Codex·ChatGPT Work에 작업 시작 요청 가능, Activity View는 사용자 화면 | Dots → 바깥 | 없음. 개인 custom MCP plugin을 dot이 쓸 수 있는지도 미확인(2차 출처) | openai.com/index/introducing-dots (2026-09-29, 12-14 갱신), openai.com/index/bringing-dots-to-more-people-in-chatgpt (12-02), apidog 블로그(12-07) |
| (공통) Poppy / Personal Agent Protocol | Sierra·Meta 등 초안(2026-10-09). 개인 에이전트가 **기업** 웹·API·MCP·에이전트와 세션/OAuth로 일하는 규격, `/.well-known/poppy.json` | 개인 에이전트 → 기업 | 바깥 앱이 개인 에이전트 작업을 읽는 규격이 아님. 초안·참조 구현 예정 단계 → 지켜보기만 | sierra.ai/blog/poppy |

## 흥미로운 우회로 (구현 안 함, 기록만)
- **Dots → Codex:** Dots가 "Codex에서 작업 시작"을 할 수 있다고 공식 글에 있다. 그렇게 생긴 Codex 스레드는 Codex app-server `thread/list`로 보일 수 있다(확인 안 됨). 보이면 치이카와 쪽에 "여우가 시작한 Codex 스레드"로 표시하는 정도는 정직하게 가능.
- **Muse → GitHub/Notion 커넥터:** 사용자가 Muse에게 결과를 특정 GitHub 저장소/Notion 페이지에 쓰라고 시키면, Studio가 그 저장소를 읽기 전용으로 가져올 수 있다. 사용자의 Muse 작업이니 Studio가 쓰는 한도는 없다.
- **공개 MCP "보고함":** Muse·Dots 둘 다 MCP를 부를 수 있으니 Studio가 HTTPS MCP 서버를 열면 그쪽에서 Studio로 결과를 보낼 수 있다. 공개 인터넷 노출·인증 설계가 필요해 보류.
