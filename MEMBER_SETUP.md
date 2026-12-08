# 회원 기능 적용
기존 프로젝트 ZIP 기준 패치입니다. 로컬 변경 사항이 있다면 main.jsx, style.css, main.py, database.py, pyproject.toml을 비교 후 병합하세요. 기존 CSV/DB는 변경하지 않습니다.

1. DBeaver에서 backend/sql/member_schema.sql 실행 (bike_db, users, sessions). 기존 테이블 유지.
2. backend/.env에 기존 DB_URL, DATA_SOURCE=db 유지, COOKIE_SECURE=false 추가. 회원 기능은 DATA_SOURCE에 관계없이 MariaDB 필요.
3. backend에서 `uv sync` 후 `uv run fastapi dev app/main.py --port 8000`.
4. frontend에서 `npm install` 후 `npm run dev -- --host localhost --port 5173 --strictPort`.
5. http://localhost:5173 에서 기존 분석 화면을 확인하고, 상단 로그인 메뉴에서 가입·로그인합니다. 로그인 성공 후 메인 대시보드로 이동합니다. 상단 회원 이름 옆의 내 정보 버튼에서 회원 정보 수정·비밀번호 변경을 확인하고 로그아웃합니다.

아이디는 영문·숫자·_.- 3~64자입니다. 회원가입·비밀번호 변경·최초 최고관리자 생성 시 신규 비밀번호는 12~128자입니다. 기존 비밀번호는 현재 길이에 관계없이 로그인과 변경 전 인증에 사용할 수 있습니다. 비밀번호 확인 값은 일치해야 합니다. 계층형 관리자 역할과 위임 범위는 적용되며, 요청 속도 제한과 운영 환경 보안 설정은 별도 배포 전 설정이 필요합니다.

## API
POST /api/auth/register, POST /api/auth/login, GET /api/auth/me, GET /api/auth/csrf, PATCH /api/auth/me, POST /api/auth/password, POST /api/auth/logout. 대시보드·대여소·기간 비교는 공개 분석 화면입니다. DB로 설정한 메뉴 활성 여부는 공개 화면에도 적용되며, 로그인한 요청은 현재 역할의 메뉴 접근·조회 권한도 필요합니다. 등록/로그인은 Origin http://localhost:5173 필요. 회원 API의 보호 요청은 로그인 필요하며 상태 변경은 X-CSRF-Token 필요. 400 입력 오류, 401 인증, 403 CSRF/Origin, 409 중복.

## 확인
`SELECT id, login_id, display_name, email, role, active FROM users;`
`SELECT user_id, created_at, expires_at, revoked_at FROM sessions;`
비밀번호 해시나 세션 토큰은 화면/로그에 공개하지 마세요.

## 관리자 기능 적용

회원 테이블을 준비한 뒤 관리자 DB 구조를 한 번 적용합니다. 다음 중 한 가지 방법만 선택하세요.

- `backend` 폴더에서 `uv run python -m alembic upgrade head` 실행
- 또는 DBeaver에서 `backend/sql/admin_schema.sql` 실행

최초 최고관리자는 `backend` 폴더에서 `uv run python -m app.seed_admin`으로 생성합니다. 아이디는 콘솔에서 입력하고 비밀번호는 숨겨진 콘솔 입력으로 받습니다. 비밀번호는 Argon2id 해시로 저장됩니다. 기존 최고관리자 계정이 있으면 다시 만들거나 비밀번호를 변경하지 않습니다. 기존 명령과의 호환을 위해 `uv run python seed_admin.py`도 사용할 수 있습니다.

일반 회원가입은 역할을 `user`로 고정합니다. 역할·상태·삭제 요청은 `admin_guard`의 잠금 행을 DB 트랜잭션에서 잠근 뒤 처리하여 동시 요청을 직렬화합니다. 마지막 활성 최고관리자의 역할 변경·비활성화·삭제는 HTTP 409로 차단합니다. 하위 회원이 남은 계정은 위임 범위를 먼저 옮겨야 삭제할 수 있습니다.

## 관리자 회원 관리 API

- `GET /api/menus`는 DB에 정한 이름과 순서, 현재 접근 가능한 활성 메뉴와 기능 권한을 반환합니다. DB_URL을 비운 CSV 개발 모드에서는 기본 공개 분석 메뉴를 사용합니다.
- `GET /api/admin/users/scoped?q=검색어&role=user&active=true`는 허용 범위 안에서 아이디·표시 이름·역할·활성 상태로 검색합니다.
- `GET /api/admin/users/{id}`는 회원 상세를 반환합니다.
- 신규 계정은 `POST /api/auth/register`를 통한 직접 회원가입으로 만듭니다.
- 다른 회원의 프로필은 관리자 화면에서 조회 전용입니다. `PATCH /api/admin/users/{id}`로 프로필을 수정하려고 하면 HTTP 403을 반환합니다. 본인 정보 수정은 `PATCH /api/auth/me`를 사용합니다.
- 역할·상태·위임 변경은 기존 관리 API에서 처리합니다. 메뉴 접근권 또는 해당 기능권이 없거나, 대상이 위임 범위 밖이면 HTTP 403을 반환합니다. 계정 변경 요청에는 CSRF 토큰이 필요합니다.

`backend/sql/member_schema.sql`은 `users`와 `sessions`를 함께 준비합니다. `backend/sql/session_schema.sql`은 동일한 `sessions` 정의를 담고 있으며, `users`만 준비된 기존 DB에 세션 테이블을 추가할 때 사용합니다.

관리자 스키마가 이미 적용된 DB에는 새 테이블이나 컬럼이 필요하지 않습니다. 이전 버전에서 최고관리자의 권한·메뉴 관리 조회 또는 수정 권한을 끈 경우에만 아래 SQL로 복구하세요.

```sql
UPDATE role_menu_permissions AS p
JOIN menus AS m ON m.id = p.menu_id
SET p.can_read = TRUE, p.can_update = TRUE
WHERE p.role_code = 'super_admin' AND m.code = 'admin_permissions'
  AND (p.can_read = FALSE OR p.can_update = FALSE);
```
