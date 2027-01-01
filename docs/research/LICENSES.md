# 참고 저장소 라이선스 목록 (Phase 0.0)

조사일 2026-12-29. 저장소 README 페이지 기준이며 LICENSE 파일 원문·commit 고정은 아직 안 했다. **코드나 에셋을 복사하기 전**에 `MAC_HANDOFF.md` 5단계대로 SHA 고정 + LICENSE/NOTICE 원문 확인.

| 저장소 | 코드 라이선스 | 에셋(그래픽/폰트) | 재사용 결정 | 신뢰도 |
|---|---|---|---|---|
| pixel-agents-hq/pixel-agents | MIT | 캐릭터는 "JIK-A-4, Metro City" 팩 기반, 별도 조건 미기재, `webview-ui/public/assets/` | 상태→애니메이션 설계·hook 이벤트 매핑 **아이디어만 참고**. 에셋 복사 안 함 | H(코드) / L(에셋) |
| quisumego/Agent-Office | MIT (Pixel Agents fork, 2026-09-23 archived) | 같은 Metro City 기반 에셋 | 참고만. archived라 의존하지 않음. Codex/Claude JSONL 로그 휴리스틱 → 우리는 공식 app-server/hook 사용 | H |
| FabienPENCHENAT/agent-office | MIT | 스프라이트는 코드로 그린 원본이라고 명시 | 읽기 전용·위임 표현 패턴 참고. 비공식 activity 파일에 의존(업데이트 시 깨질 수 있다고 본인 명시) → 그 방식은 안 씀 | H |
| steipete/CodexBar | MIT (2차 출처) | 미확인 | 코드 복사 없음. 사용자가 설치했을 때 CLI JSON 읽기 옵션만. web/cookie 소스 금지 | M |
| tddworks/ClaudeBar | Apache-2.0 (+NOTICE), notch view의 matrix-swift는 별도 라이선스(재배포 제한) | 아이콘·스크린샷 라이선스 미기재 | 메트릭 정규화·경고 색 **패턴만** 참고 | H |
| xiangking/agent-pet | **미확인** (fetch 한도) | 미확인 | 확인 전 아무것도 복사 금지. atlas 규격(1536×1872, 8×9, 192×208)은 spec 기재값만 사용, 어댑터는 manifest 검증 후 import | — |
| ifBars/agent-pets | MIT | 에셋 라이선스 미기재, Codex pet 패키지 형식(`pet.json` + spritesheet) | 상태 파일 import 인터페이스 참고 | H(코드) |
| BloopAI/vibe-kanban | Apache-2.0 (2차 출처) | — | worktree-per-task 설계 참고, 코드 복사 없음 | M |

## 원칙
- 지금 nyang-studio 코드에는 위 저장소의 코드·에셋이 **한 줄도 들어 있지 않다.**
- 복사가 필요해지면: repo@SHA:path, LICENSE 원문, NOTICE, attribution을 `docs/research/REUSE.md`에 남기고 Apache-2.0은 NOTICE 유지.
- 라이선스가 불명확한 그래픽은 쓰지 않고 원본 제작 또는 사용자가 권리를 가진 파일로 교체.

## nyang-studio 자체 의존성 (backend 뼈대)
| 패키지 | 라이선스 |
|---|---|
| fastapi | MIT |
| pydantic | MIT |
| uvicorn | BSD-3-Clause |
| pytest (dev) | MIT |
| httpx (dev, TestClient) | BSD-3-Clause |
