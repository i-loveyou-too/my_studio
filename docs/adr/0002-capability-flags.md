# ADR-0002 provider별 capability flag와 정직한 상태

- 상태: 채택
- 결정: 각 어댑터는 OBSERVE/DISPATCH/APPROVE/CANCEL/RESUME/QUOTA/CONTEXT/IMPORT/DEEP_LINK마다 `supported|partial|manual|unsupported|unknown`과 `verification`(`doc_only|fixture_tested|device_verified`)을 선언한다. 지금은 전부 `doc_only` 또는 `fixture_tested`. `device_verified`는 Mac 증거(`docs/evidence/`)가 있어야만 올린다.
- 결과: UI는 "문서상 지원(미검증)"과 "실기기 확인"을 구분해 보여줄 수 있다.
