# 공공자전거 대여소 재배치

React + Vite / Python 3.12 FastAPI / MariaDB(SQLAlchemy, PyMySQL) 기반 분석 웹앱입니다. 대시보드, 대여소 조회·상세, 기간 비교, 회원 기능과 관리자 역할·권한·위임 범위 관리 기능을 제공합니다. 집계 Excel 업로드, 원본 데이터 관리, 재배치 요청 기능은 아직 구현되지 않았습니다.

## 실행 (Windows, VS Code 터미널 2개)

백엔드:
```powershell
cd backend
uv sync --python 3.12
uv run fastapi dev app/main.py --host localhost --port 8000
```
프런트엔드:
```powershell
cd frontend
npm install
npm run dev -- --host localhost --port 5173 --strictPort
```
웹: http://localhost:5173 / API 문서: http://localhost:8000/docs

## 데이터
개발용 `station_hourly.csv`는 SYNCBOX 출력 자체가 아닙니다. 2026-06-01 07:00 이상 10:00 미만, 2,789개 대여소 × 3시간 = 8,367행입니다. 원본 대여·반납 50,000행 중 기간 및 기준표 조건에 해당하는 48,694건을 집계했습니다. 갱신 파일은 미반영입니다. CSV 분석 모드를 사용할 수 있지만, 회원 세션과 보호된 분석 API가 MariaDB를 사용하므로 로그인 기반 앱 실행에는 MariaDB 연결이 필요합니다. 화면 업로드 시각은 미반영으로 표시합니다.

## MariaDB 연결
1. DBeaver에서 `backend/schema.sql`과 `backend/member_schema.sql`을 실행합니다. 기존 테이블이 있으면 실제 구조와 비교한 뒤 진행합니다.
2. backend에서 `.env.example`을 `.env`로 복사하고 DB_URL에 로컬 계정 정보를 입력합니다. `DATA_SOURCE=csv`는 분석 데이터를 CSV에서 읽습니다. 대시보드 조회는 로그인 없이 가능하며, 회원 기능은 MariaDB 연결이 필요합니다.
3. MariaDB의 `bike_db` 테이블이 준비되면 backend에서 `uv run python import_data.py`를 실행합니다. 이 스크립트는 집계 CSV를 기간 단위로 트랜잭션 교체하며 관리자 업로드 검증 기능은 아닙니다.
4. 백엔드를 재시작합니다. 회원 기능 설정은 [MEMBER_SETUP.md](MEMBER_SETUP.md)를 참고합니다.

## 화면 및 구조
- 대시보드: KPI 2개(대여, 순유출), 시간대별 대여·반납, 상위 10개 순유출 순위.
- 대여소 조회: 전체 목록, 검색·권역·대여소 필터, 순위 정렬·페이지 이동, 후보 필터(기간 순유출 +10건 이상).
- 상세: 거치 용량, 시간대별 집계, 후보 선정 이유. 목록 상태 유지.
- 기간 비교: 동일 조건의 1시간 순유출 비교.
- backend/app/main.py: 집계 조회 API, backend/app/database.py: DB 설정, backend/import_data.py: 초기 집계 적재.
- frontend/src/main.jsx: 화면 및 API 연결, style.css: 공통 UI.

## 디자인 및 자료
배경 #F4F7FA, 본문 #12304A, 강조 #007A76. 제공 EDU 로고 사용. 첫 화면 자전거 사진 대신 직접 작성한 SVG 일러스트를 임시 사용(외부 사진 미사용). 실제 재고가 아닌 순유출 지표를 표시합니다. 교육용 수정 시각 포함 데이터입니다. 원본 출처 URL은 제공 자료에서 확인되지 않았습니다.

## API
대시보드 API는 로그인 없이 조회할 수 있습니다. `GET /api/periods`, `GET /api/analysis?period_start=...&region=...&station=...`, `GET /api/stations/{station_id}`를 제공합니다. 회원 API는 `POST /api/auth/register`, `POST /api/auth/login`, `GET /api/auth/me`, `GET /api/auth/csrf`, `PATCH /api/auth/me`, `POST /api/auth/password`, `POST /api/auth/logout`입니다. 로그인 성공 후 메인 대시보드로 이동하며, 상단의 회원 이름 옆 `내 정보` 버튼으로 회원 정보를 확인할 수 있습니다. 회원 API의 세부 설정과 확인 방법은 [MEMBER_SETUP.md](MEMBER_SETUP.md)를 참고합니다.

## 관리자 기능

관리자 역할은 최고관리자, 중간관리자, 일반 관리자, 사용자 순서입니다. 최고관리자는 관리자 설정 화면에서 메뉴와 역할별 기능 권한을 설정하고, 회원에게 역할과 위임 관리자를 지정할 수 있습니다. 관리자 권한 변경, 계정 활성화, 메뉴 변경은 감사 이력에 기록됩니다. 마지막 활성 최고관리자는 강등하거나 비활성화할 수 없습니다.

회원 테이블을 준비한 뒤 관리자 테이블 구조를 적용해야 합니다. 적용 방법은 둘 중 하나를 선택합니다.

- 백엔드 폴더에서 `uv run python -m alembic upgrade head` 실행
- 또는 DBeaver에서 `backend/admin_schema.sql` 실행

두 방법을 모두 실행하지 마세요. 구조 적용 후 `backend` 폴더에서 `uv run python seed_admin.py`를 실행해 최초 최고관리자를 만듭니다. 스크립트가 아이디와 프로필, 비밀번호를 대화식으로 입력받고 비밀번호는 화면에 표시하지 않습니다. 최고관리자 계정이 이미 있으면 기존 계정을 수정하지 않습니다.
## 변경 파일 안내

| 파일 | 변경 내용 |
|---|---|
| `backend/app/auth.py` | 회원가입·로그인·세션·CSRF 처리를 담당합니다. 회원가입 역할을 `user`로 고정하고, Argon2id 해시와 비어 있지 않은 비밀번호 입력을 사용합니다. |
| `backend/app/admin.py` | 역할 계층과 위임 범위를 검사하고 회원 역할·상태·삭제, 메뉴 권한과 감사 이력을 처리합니다. 마지막 활성 최고관리자 보호는 `admin_guard` 트랜잭션 잠금으로 직렬화합니다. |
| `backend/app/main.py` | 공개 분석 API와 회원·관리자 라우터를 연결하고, 권한 저장 PUT 및 회원 삭제 DELETE 요청을 CORS에서 허용합니다. |
| `backend/admin_schema.sql` | 위임 범위·메뉴·역할별 권한·감사 이력·`admin_guard` 구조와 초기 권한 데이터를 만드는 DBeaver용 SQL입니다. |
| `backend/alembic.ini`, `backend/alembic/` | 동일한 DB 구조 변경을 Alembic 마이그레이션으로 관리합니다. `admin_schema.sql`과 둘 중 하나만 적용합니다. |
| `backend/app/seed_admin.py`, `backend/seed_admin.py` | 콘솔에서 최초 최고관리자를 생성합니다. 비밀번호 입력은 숨기고 Argon2id 해시로 저장하며, 기존 계정을 덮어쓰지 않습니다. 루트 스크립트는 호환용 진입점입니다. |
| `backend/.env.example` | 로컬 실행용 환경변수 예시입니다. 실제 계정이나 비밀번호는 포함하지 않습니다. |
| `backend/pyproject.toml`, `backend/uv.lock` | Alembic 의존성과 pytest 실행 설정을 반영합니다. |
| `backend/tests/test_auth_validation.py` | 회원 입력값·비밀번호 규칙·공개 분석 API 동작을 확인하는 테스트입니다. |
| `frontend/src/main.jsx` | 대시보드 화면과 상단 로그인 후 메뉴, 홈 이동, 반응형 헤더를 구성합니다. |
| `frontend/src/Member.jsx` | 로그인·가입·내 정보·비밀번호 변경 및 세션 복원과 화면 전환을 담당합니다. 로그인 후 대시보드로 이동합니다. |
| `frontend/src/Admin.jsx` | 최고관리자 권한·감사 이력과 위임 회원의 역할·상태·범위 및 삭제 UI를 제공합니다. |
| `frontend/src/style.css` | 좁은 화면에서도 헤더와 화면 조작 요소가 유지되도록 반응형 스타일을 보완합니다. |
| `MEMBER_SETUP.md` | 회원 기능과 관리자 DB 구조 적용, 최초 최고관리자 생성 절차를 안내합니다. |
| `README.md` | 프로젝트 기능, 실행 방법, API, 마이그레이션 방법과 파일별 역할을 안내합니다. |

## 최초 최고관리자 생성

관리자 DB 구조를 적용한 뒤 `backend` 폴더에서 `uv run python -m app.seed_admin`을 실행합니다. 아이디는 콘솔에서 입력하고 비밀번호는 `getpass`로 입력하므로 화면에 표시되지 않습니다. `backend/seed_admin.py`는 같은 명령을 실행하는 호환용 진입점입니다. 비밀번호는 Argon2id 해시로 저장됩니다.

계정 역할·상태·삭제 변경은 `admin_guard`의 단일 행 잠금을 같은 DB 트랜잭션에서 사용합니다. 이 잠금으로 동시 변경을 직렬화한 뒤 마지막 활성 최고관리자 여부를 확인합니다. 마지막 활성 최고관리자의 역할 변경·비활성화·삭제는 HTTP 409로 거부됩니다. 하위 회원이 남은 계정은 먼저 위임 범위를 옮겨야 삭제할 수 있습니다.
