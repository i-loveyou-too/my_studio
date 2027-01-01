# ADR-0003 한도·컨텍스트·비용 정규화

- 상태: 채택
- 결정:
  - 한도(QuotaWindow)는 계정+model_group+bucket 단위. 같은 계정 세션 여러 개가 있어도 한 번만 저장·집계.
  - `used_pct`와 `remaining_pct`는 별도 필드. 공급자가 used만 주면 remaining=100−used를 `derived`로 계산. 0–100 밖이면 값 대신 `quality=unavailable, error_code=out_of_range`.
  - 값이 없으면 `None` + `quality=unavailable`. **0이나 100으로 채우지 않는다.**
  - 신선도: observed_at + stale_after(기본 15분) 지나면 `stale`.
  - 컨텍스트는 세션 단위. 분모(window)를 모르면 % 없이 토큰 수만. 누적 토큰을 분모로 쓰지 않는다. Claude statusline `used_percentage`는 auto-compact 창 기준이므로 `basis=auto_compact_window` 표시.
  - 비용은 subscription / billed / estimate / reserved 분리. Claude `total_cost_usd`, `--max-budget-usd`는 estimate.
