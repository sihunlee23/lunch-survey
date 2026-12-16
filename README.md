<div align="center">

# 🍱 희망 급식 메뉴 · 건의사항 조사

**직원이 먹고 싶은 메뉴를 추천 · 투표하고 건의사항을 남기는 사내 게시판 웹앱**

![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white) ![Flask](https://img.shields.io/badge/Flask-3-000000?logo=flask&logoColor=white) ![Supabase](https://img.shields.io/badge/Supabase-Postgres-3FCF8E?logo=supabase&logoColor=white) ![Vercel](https://img.shields.io/badge/Vercel-deploy-000000?logo=vercel&logoColor=white) ![pytest](https://img.shields.io/badge/pytest-tests-0A9EDC?logo=pytest&logoColor=white)

</div>

HTML 시연본을 **Flask + SQLite** 로컬 웹앱으로 옮긴 것입니다.

- 비밀번호 검증·권한·중복 방지·입력 검증을 모두 **서버**에서 처리
- 다른 사람의 변경은 **5초 폴링**으로 반영 (탭이 숨겨지면 폴링 중지)
- 디자인(코르크 벽, 포스트잇, 선정 도장, 반응형)은 아티팩트 그대로

## 실행 방법 (Windows PowerShell 기준)

```powershell
# 1) 가상환경 만들고 켜기
python -m venv .venv
.venv\Scripts\activate

# 2) 패키지 설치
pip install -r requirements.txt

# 3) 환경변수 파일 (처음 한 번)
copy .env.example .env
#    .env 를 열어 SECRET_KEY 를 아래 명령 결과로 바꾸세요
python -c "import secrets; print(secrets.token_hex(32))"

# 4) DB 생성 + 예시 데이터
flask --app lunch init-db
flask --app lunch seed

# 5) 실행
flask --app lunch run --port 5000
```

브라우저에서 <http://127.0.0.1:5000> 접속.

같은 네트워크의 다른 PC에서 테스트할 때는 `flask --app lunch run --host 0.0.0.0 --port 5000` 으로 실행하고 `http://<이 PC의 IP>:5000` 으로 접속합니다. (Windows 방화벽에서 5000 포트 허용이 필요할 수 있어요.)

macOS/Linux는 `source .venv/bin/activate`, `cp .env.example .env` 를 쓰면 됩니다.

## 배포 (GitHub + Vercel + Supabase)

| 구분 | 이름 / 주소 |
|---|---|
| Supabase | Postgres (서울 리전) |
| Vercel | Flask 서버리스 배포 |

- 진입점: 루트 `app.py` (Vercel Flask 기본 방식). 환경변수 `DATABASE_URL` 이 있으면 Postgres를, 없으면 SQLite를 씁니다.
- Vercel 환경변수: `SECRET_KEY`, `STAFF_PASSWORD`, `ADMIN_PASSWORD`, `DATABASE_URL`(Supabase 트랜잭션 풀러, 6543 포트), `POLL_INTERVAL_SEC`
- 실제 값은 Git에 올리지 않습니다.
- 스키마 변경: `supabase/migrations/` 에 SQL 파일 추가 → `supabase db push --remote --password <DB비밀번호>`
- 다시 배포: `vercel deploy --prod` (GitHub 자동 배포는 Vercel GitHub 앱 연결 후 사용 가능)
- 모든 테이블에 RLS를 켜고 정책은 두지 않았습니다. Supabase REST API(anon 키)로는 데이터에 접근할 수 없고, 앱만 DB에 직접 접속합니다.
- 서버리스 특성상 로그인 시도 제한(메모리 카운터)은 인스턴스마다 따로 셉니다.

## 비밀번호 바꾸기

`.env` 파일의 값을 고치고 서버를 다시 시작하면 됩니다.

```
STAFF_PASSWORD=1234   # 직원용
ADMIN_PASSWORD=4321   # 관리자용
```

1234 / 4321 은 **로컬 개발용 기본값**입니다. 실제로 쓰기 전에 반드시 바꾸세요.
`SECRET_KEY` 를 바꾸면 모든 로그인 세션이 끊기고, 기존 추천 기록의 추천자 키와 맞지 않게 되어 같은 사람이 다시 추천할 수 있게 됩니다. 운영 중에는 바꾸지 마세요.

## 관리 명령

| 명령 | 설명 |
|---|---|
| `flask --app lunch init-db` | 스키마를 새로 만듭니다. **기존 데이터는 모두 지워집니다.** |
| `flask --app lunch seed` | 예시 메뉴 3개, 건의사항 2개, 추천 몇 건을 넣습니다. (빈 DB에서만 동작) |
| `flask --app lunch backup` | `instance/backups/lunch-날짜-시각.db` 로 백업합니다. `--dest 폴더` 로 위치 지정 가능 |

## 테스트

```powershell
pytest
```

## 폴더 구조

```
lunch/                  애플리케이션 패키지
  __init__.py           create_app(), 설정, CSRF, 오류 응답, 로깅
  db.py                 SQLite 연결(WAL·외래키·busy_timeout), 트랜잭션, CLI
  schema.sql            테이블 생성 SQL
  seed.py               예시 데이터
  auth.py               로그인/로그아웃/내 정보, 권한 데코레이터, 로그인 시도 제한
  api.py                화면, 상태(폴링), 메뉴·건의 등록, 추천
  admin.py              선정/비선정/되돌리기/답변, 처리 이력, CSV 내보내기
  utils.py              정규화, 추천자 키(HMAC), 입력 검증, rev 증가
  templates/index.html  화면 마크업
  static/css/app.css    스타일
  static/js/app.js      프론트엔드 (fetch + 폴링)
instance/lunch.db       DB 파일 (Git 제외)
logs/app.log            오류·관리자 처리 로그 (Git 제외)
tests/                  pytest
```

## API 요약

| 메서드 | 경로 | 권한 |
|---|---|---|
| POST | `/api/login` · `/api/logout` | 누구나 · 로그인 |
| GET/PUT | `/api/me` | 로그인 / 직원 |
| GET | `/api/state?rev=N` | 로그인 |
| POST | `/api/menus`, `/api/menus/<id>/vote` | 직원 |
| POST | `/api/suggestions`, `/api/suggestions/<id>/vote` | 직원 |
| POST | `/api/admin/menus/<id>/select` · `reject` · `revert` | 관리자 |
| PUT | `/api/admin/suggestions/<id>/reply` | 관리자 |
| GET | `/api/admin/logs`, `/api/admin/export/menus.csv`, `/api/admin/export/suggestions.csv` | 관리자 |

쓰기 요청은 모두 `X-CSRFToken` 헤더가 필요합니다. 오류는 `{"error": "안내 문구"}` 형식의 JSON으로 돌아옵니다.

## 구현 범위 메모

**1차에 포함:** 요구사항 필수 항목 전부, 2-2 권장 중 로그인 시도 제한(IP당 1분 10회), CSV 내보내기, DB 백업 명령, 로그 파일.

**1차에 미포함:**
- 관리자 게시물 숨김: DB에 `is_hidden` 칸이 있고 조회 쿼리도 숨긴 글을 빼지만, 숨김/복구 API와 화면은 아직 없습니다.
- 2차 범위: 사내 SSO/사번 로그인(지금의 "이름+부서"로는 본인 확인이 안 되어 남의 이름으로 추천하는 것을 막을 수 없음), 운영 서버 배포(waitress/gunicorn + HTTPS, `SESSION_COOKIE_SECURE=True`), SSE/WebSocket 실시간 반영, PostgreSQL 전환.

`flask run` 은 로컬 테스트용 개발 서버입니다. 여러 사람이 늘 쓰는 환경이라면 Windows에서는 `waitress` 로 실행하세요.
