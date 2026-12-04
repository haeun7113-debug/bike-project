# 회원 기능 적용
기존 프로젝트 ZIP 기준 패치입니다. 로컬 변경 사항이 있다면 main.jsx, style.css, main.py, database.py, pyproject.toml을 비교 후 병합하세요. 기존 CSV/DB는 변경하지 않습니다.

1. DBeaver에서 backend/member_schema.sql 실행 (bike_db, users, sessions). 기존 테이블 유지.
2. backend/.env에 기존 DB_URL, DATA_SOURCE=db 유지, COOKIE_SECURE=false 추가. 회원 기능은 DATA_SOURCE에 관계없이 MariaDB 필요.
3. backend에서 `uv sync` 후 `uv run fastapi dev app/main.py --port 8000`.
4. frontend에서 `npm install` 후 `npm run dev -- --host localhost --port 5173 --strictPort`.
5. http://localhost:5173 에서 기존 분석 화면을 확인하고, 상단 로그인 메뉴에서 가입·로그인합니다. 로그인 성공 후 메인 대시보드로 이동합니다. 상단 회원 이름 옆의 내 정보 버튼에서 회원 정보 수정·비밀번호 변경을 확인하고 로그아웃합니다.

아이디는 영문·숫자·_.- 3~64자입니다. 비밀번호는 필수 입력이며 길이나 문자 조합 규칙은 두지 않습니다. 비밀번호 확인 값은 일치해야 합니다. 계층형 관리자 역할과 위임 범위는 적용되며, 요청 속도 제한과 운영 환경 보안 설정은 별도 배포 전 설정이 필요합니다.

## API
POST /api/auth/register, POST /api/auth/login, GET /api/auth/me, GET /api/auth/csrf, PATCH /api/auth/me, POST /api/auth/password, POST /api/auth/logout. 분석 API는 로그인 없이 사용할 수 있습니다. 등록/로그인은 Origin http://localhost:5173 필요. 회원 API의 보호 요청은 로그인 필요하며 상태 변경은 X-CSRF-Token 필요. 400 입력 오류, 401 인증, 403 CSRF/Origin, 409 중복.

## 확인
`SELECT id, login_id, display_name, email, role, active FROM users;`
`SELECT user_id, created_at, expires_at, revoked_at FROM sessions;`
비밀번호 해시나 세션 토큰은 화면/로그에 공개하지 마세요.

## 관리자 기능 적용

회원 테이블을 준비한 다음 관리자 구조를 한 번만 적용합니다. 다음 중 한 가지 방법을 선택하세요.

- `backend` 폴더에서 `uv run python -m alembic upgrade head` 실행
- DBeaver에서 `backend/admin_schema.sql` 실행

두 방법을 연달아 실행하지 마세요. 구조 적용 후 `backend` 폴더에서 `uv run python seed_admin.py`를 실행해 최초 최고관리자를 생성합니다. 스크립트는 아이디와 프로필, 비밀번호를 입력받으며 비밀번호는 입력 중 표시되지 않습니다. 기존 최고관리자가 있으면 생성이나 비밀번호 변경을 하지 않습니다.

최고관리자는 상단의 **관리자 설정**에서 메뉴 활성화와 역할별 메뉴 및 기능 권한을 조정하고, 회원 역할과 위임 관리 범위를 관리할 수 있습니다. 중간관리자와 일반 관리자는 본인에게 위임된 하위 회원만 관리합니다. 마지막 활성 최고관리자는 강등하거나 비활성화할 수 없습니다. 권한과 회원 상태 변경은 관리자 감사 이력에 남습니다.
