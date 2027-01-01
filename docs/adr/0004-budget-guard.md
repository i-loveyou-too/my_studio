# ADR-0004 API 예산 가드

- 상태: 채택
- 결정: 월 추가 API 예산 목표 30,000원(soft stop), 절대 상한 50,000원(hard cap, 어떤 예외로도 초과 불가), 25,000원에서 절약 안내. API 자동 전환 기본 OFF.
- 유료 호출 전: billing_mode가 unknown이면 거부 → 요청별 보수적 예약 금액 계산 → lock 안에서 (정산+예약 합계 + 새 예약) ≤ 한도 확인 → 예약 → 실행 → 실제/확정 추정치로 정산(남은 예약 해제).
- 같은 idempotency key 예약은 한 번만.
- 외부 결제 플랫폼에서 이미 발생한 비용은 막을 수 없음을 UI 문구에 명시("보장" 표현 금지).
- 구독 로그인 실행(billing_mode=subscription)은 원화 예산을 차감하지 않지만 quota hard gate는 적용.
