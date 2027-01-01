# ADR 0010 — 냥핸드 서버에 배포, Mac은 Runner만 (2026-12-29)

## 결정
- 웹 화면·FastAPI·PostgreSQL·Crosswalk 연동·피클 agent link는 냥핸드 운영 서버에서, **냥핸드와 따로 도는 Docker Compose 프로젝트 `nyang-studio`**로 운영한다.
  - 별도 이름(컨테이너 `nyang-studio-*`), 별도 네트워크(`db`는 internal, 바깥으로 안 나감), 별도 볼륨(`pg_data`, `app_data`), 별도 PostgreSQL 16 컨테이너. 냥핸드 DB는 건드리지 않는다.
  - 포트는 서버의 127.0.0.1에만(기본 8787 API, 8788 agent link, `.env`에서 바꿈). 바깥 공개는 기존 리버스 프록시가 HTTPS로.
  - 설정·비밀·백업은 코드 밖 `~/nyang-studio-config/`(`.env`, `secrets/master_key`, `secrets/pg_password`, `backups/`). 새 버전을 풀어도 남는다.
- Mac은 **Runner만**: 서버로 **밖으로만** HTTPS 연결해 명령을 받아 Codex·Claude Code·Antigravity를 실행하고 상태를 올린다. Mac에 열린 포트 없음.
- 인증: 비밀번호 로그인(scrypt, 주소당 10분 5회·전체 20회 제한) 또는 서버에서 만든 1회용 연결 코드. 세션 쿠키는 Secure·HttpOnly·SameSite=Strict, CSRF 헤더 필요(ADR 0008 그대로). 공개 주소 하나만 Host로 허용.
- 비밀값 암호화: Crosswalk 키·Runner 토큰은 AES-256-GCM으로 DB에 저장, 마스터 키는 DB 밖 비밀 파일. 서버는 마스터 키 없이 시작하지 않고, 다른 키로는 열리지 않는다. API는 "설정됨"만 알려 준다.
- Runner 보안: https 아닌 바깥 주소 거부, 토큰은 Mac의 0600 파일, 1회용 표(서버·Mac 양쪽 검사), 첨부는 sha256으로만 내려받고 내용 확인, `--roots`로 Mac에서 작업할 폴더 제한.
- 백업: `deploy/server/backup.sh`(pg_dump, 14개 보관)를 손으로 또는 경림님이 직접 cron에 넣을 때만. 컨테이너 안에는 예약 작업이 없다.
- AI 호출 원칙은 그대로: 서버도 Runner도 스스로 모델을 부르지 않는다.

## 위험과 한계
- 서버가 뚫리면 서버가 표에 서명할 수 있으므로 Runner에 명령을 보낼 수 있다. Runner의 명령·옵션 허용 목록과 `--roots`가 피해를 좁힌다. Mac에서 Runner를 멈추면(launchctl bootout) 끊긴다.
- 화면에서 비밀번호 로그인 입력란은 디자인 작업에 요청했다(지금 화면은 연결 코드 입력만 있음).
