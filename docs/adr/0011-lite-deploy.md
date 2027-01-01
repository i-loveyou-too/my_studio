# ADR 0011 — 냥핸드 서버 경량 배포 (Docker 없음, https://aimon.teamzsoft.com/nyangstudio/)

날짜: 2026-12-29 · 상태: 채택 (ADR 0010의 Docker 방식은 대안으로 남김)

## 배경
냥핸드 서버: Ubuntu 24.04, 2코어, RAM 2GB(가용 1.5GB), swap 512MB 중 483MB 사용, Docker 없음, nginx 1.24 + PM2 운영 중.
냥핸드(/home/clover/nyanghand)와 AIMON(aimon.teamzsoft.com, mathcheck)에 영향이 없어야 한다.

## 결정
- 실행: PM2 앱 `nyang-studio` 하나가 `run.sh api` → `python -s -m nyang_studio serve --host 127.0.0.1 --port 8787 --with-agent-link`.
  `/agent/*`·`/mcp`는 같은 프로세스의 `Combined` 디스패처가 피클 연결 앱으로 보낸다. 실측 RSS 66~68MB
  (따로 띄우면 66 + 52MB). `NYANG_AGENT_MODE=separate`로 8788 별도 프로세스도 가능.
- 화면: nginx가 `/var/www/nyang-studio/current`(릴리스별 복사본)를 정적으로 보낸다. Python은 화면을 안 보낸다.
- 기록: 기본 SQLite(추가 메모리 0). PostgreSQL이 이미 켜져 있고 경림님이 고르면 `nyang_studio` 전용 계정·DB
  (REVOKE PUBLIC, 접속 10개). PostgreSQL을 새로 설치하지 않는다(+60~120MB).
- 서버 모드: `NYANG_PUBLIC_HOST`가 있으면 서버 모드 — 비밀값·Runner 토큰은 DB에 암호화(master_key 파일 0600), 쿠키 Secure,
  Host·Origin은 그 주소만.
- nginx: 새 사이트 파일 1개 + `conf.d`에 `nyang_studio_*` 이름의 limit_req_zone만. `limit_req_status 429`는 우리 server 블록 안.
  `listen 443 ssl http2`(1.24는 `http2 on` 미지원), IPv6가 없으면 `[::]` listen을 뺀다. 항상 `nginx -t` 후 reload,
  실패하면 추가한 파일만 되돌린다. API 문서 경로는 바깥에서 403.
- 인증서: HTTP로 먼저 열어 `/.well-known/acme-challenge/`만 응답 → `certbot certonly --webroot` → HTTPS. 약관 동의는 certbot이 직접 물음.
- 릴리스: `releases/<버전>` + `current` 심볼릭 링크. update는 백업 후 교체, rollback은 링크만 되돌리고 `--with-data`일 때만 백업 복구.
- 금지: cron·systemd 예약, `pm2 delete/stop all`, 묻지 않는 `pm2 save`, 0.0.0.0 바인딩.

## 확인 (클라우드, 서버와 같은 nginx 1.24.0 · PM2 7)
HTTPS 화면 200, 프리셋 JSON 200, 세션 없는 API 401, 문서 403, 피클 연결 꺼짐 503, 점 파일 403, HTTP→HTTPS 301,
낯선 Host 421, 로그인 7번째부터 429, 비밀번호 로그인 후 대화 목록 200, PM2 한 프로세스 67MB / 따로 66+52MB.

## 2차 결정 (2026-12-29 08:21, 경림님): 하위 경로
- 주소는 `https://aimon.teamzsoft.com/nyangstudio/`. 새 도메인·인증서 없이 기존 aimon HTTPS server 블록에
  `include /etc/nginx/snippets/nyang-studio.conf;` 한 줄(BEGIN/END 표시 포함 세 줄)만 넣는다. 그래서 별도 사이트 파일·certbot 단계는 뺐다.
- `deploy/lite/nginx_attach.py`가 주석·따옴표를 무시하고 중괄호를 세어 그 호스트의 443 server 블록이 정확히 1개인지,
  `/nyangstudio`와 겹치는 location이 없는지, server 바로 아래 rewrite/return이 없는지 확인한 뒤 닫는 중괄호 앞에 넣는다.
  detach는 그 세 줄만 지워 원래 파일과 바이트 단위로 같아진다(테스트).
- 조각의 location은 전부 `/nyangstudio` 아래이고 `^~`라서 기존 정규식 location이 가로채지 않는다. listen·인증서·HSTS는 기존 것.
  nginx가 `rewrite ^/nyangstudio(/.*)$ $1 break`로 앞부분을 떼고 넘기므로 API 코드는 경로를 모른다.
  예외는 쿠키 경로(`NYANG_BASE_PATH` + `/api/v1`)와 서버가 출력하는 주소(피클 안내, 연결 코드).
- 순서: install(127.0.0.1만) → set-password·runner-token → verify(비밀번호 없음·무인증 접근·키 없는 피클·낯선 Host·외부 바인딩·권한이면 막힘)
  → publish(백업 → 쓰기 → nginx -t → reload → 바깥에서 작업실 200/401/404와 기존 `/`·`/nyanghand/` 응답이 전과 같은지 확인).
- 알려 둔 위험: 같은 origin이라 AIMON·냥핸드에 XSS가 생기면 로그인된 브라우저에서 작업실 API도 부를 수 있다. 별도 서브도메인이 더 안전하다.
- 피클(모몽가)은 Crosswalk 대상 없이 대화를 열 수 있고, 메시지는 작업실 자체 에이전트 연결의 맡길 일로 올라간다(모델 호출 0).

확인(클라우드, nginx 1.24.0·PM2 7.1.4, 가짜 aimon 사이트에 /, /nyanghand/, /omok/, 정적 파일 정규식 location):
`/nyangstudio` 301, 화면·프리셋 200, API 200, 무로그인 401, 문서 404, 점 파일 403, 피클 꺼짐 503, 프리셋 png가 기존 정규식에 안 걸림,
로그인 쿠키 Path=/nyangstudio/api/v1·Secure, /nyanghand 요청에 쿠키 없음, Runner 토큰 200·틀린 토큰 401,
publish 실패(깨진 조각) 시 사이트 파일 원상복구, unpublish·uninstall 뒤 사이트 파일이 원본과 동일, update 0.4.1 → rollback 0.4.0.

## 3차 (2026-12-29 09:40): 공개 포트 4433, 사용자 설정 보존 (v0.4.1)
- 경림님은 `https://aimon.teamzsoft.com:4433/nyangstudio/`로 접속. 0.4.0은 허용 Origin을 `https://{host}`만 넣어서 :4433의 로그인 POST가 403이 될 수 있었다.
- `NYANG_PUBLIC_PORT`(기본 443): 허용 Origin에 `https://host:port` 추가, 피클 안내·연결 코드 주소에 포트 포함, nginx_attach가 그 포트로 listen하는 블록만 고름, 배포 스크립트의 바깥 확인도 그 포트.
- `write_env`는 관리하는 키만 다시 쓰고 나머지 줄(예: 임시로 넣은 `NYANG_ALLOWED_ORIGINS`)은 남긴다. update도 write_env를 불러 새 키를 채운다. 바꾸기 전 파일은 `config/env.bak`.
- 스크립트는 HOST·경로·포트를 명령줄 → config/env → 기본값 순으로 읽는다. `sudo`가 환경 변수를 지우므로 `sudo env NYANG_PUBLIC_PORT=… python3`로 넘긴다.
- 고친 버그: 셸 함수 `install`이 `/usr/bin/install`을 가려서 `command install`로 부름. 한글이 섞인 토큰이 500 대신 401.
