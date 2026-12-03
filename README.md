# 공공자전거 대여소 재배치 — 기본 웹앱

React + Vite / Python 3.12 FastAPI / MariaDB(SQLAlchemy, PyMySQL) 기반 사용자 분석 화면입니다. 지도, 관리자, 회원가입·로그인·회원 관리, 권한, 파일 업로드, 회원별 기능은 제외했습니다. 점검 요청 저장·처리 및 Alembic 마이그레이션은 후속 구현 범위입니다. 현재 SQL 스키마로 초기 테이블을 생성합니다.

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
기본 CSV 모드로 별도 DB 설치 없이 실행합니다. 첨부 원본에서 생성한 개발용 station_hourly.csv는 SYNCBOX 출력 자체가 아닙니다. 2026-06-01 07:00 이상 10:00 미만, 2,789개 대여소 × 3시간 = 8,367행. 이벤트 없는 시간대도 0으로 유지합니다. 원본 대여·반납 50,000행 중 기간 및 기준표 조건에 해당하는 48,694건을 집계했습니다. 갱신 파일은 미반영입니다. 문자열 ID의 앞자리 0을 보존합니다. 실제 SYNCBOX 결과 CSV를 동일 헤더의 `backend/data/station_hourly.csv`로 교체하면 됩니다. 화면 업로드 시각은 미반영으로 표시합니다.

## MariaDB 연결
1. DBeaver에서 `backend/schema.sql` 실행 (DB 생성 권한 필요).
2. backend에서 `.env.example`을 `.env`로 복사하고 DB_URL에 실제 로컬 계정·비밀번호 입력, DATA_SOURCE=db 설정.
3. backend에서 `uv run python import_data.py` 실행. CSV 집계 결과를 기간 단위로 트랜잭션 교체합니다. 관리자 업로드 검증 기능은 아닙니다.
4. 백엔드를 재시작합니다. 원본 CSV는 data 폴더에 보관하며 원본 조회용 관리자 테이블은 제외했습니다.

## 화면 및 구조
- 대시보드: KPI 2개(대여, 순유출), 시간대별 대여·반납, 상위 10개 순유출 순위.
- 대여소 조회: 전체 목록, 검색·권역·대여소 필터, 순위 정렬·페이지 이동, 후보 필터(기간 순유출 +10건 이상).
- 상세: 거치 용량, 시간대별 집계, 후보 선정 이유. 목록 상태 유지.
- 기간 비교: 동일 조건의 1시간 순유출 비교.
- backend/app/main.py: 집계 조회 API, backend/app/database.py: DB 설정, backend/import_data.py: 초기 집계 적재.
- frontend/src/main.jsx: 화면 및 API 연결, style.css: 공통 UI.

## 디자인 및 자료
배경 #F4F7FA, 본문 #12304A, 강조 #007A76. 제공 EDU 로고 사용. 첫 화면 자전거 사진 대신 직접 작성한 SVG 일러스트를 임시 사용(외부 사진 미사용). 실제 재고가 아닌 순유출 지표를 표시합니다. 교육용 수정 시각 포함 데이터입니다. 원본 출처 URL은 제공 자료에서 확인되지 않았습니다.

## 기본 API
GET /api/periods, GET /api/analysis?period_start=...&region=...&station=..., GET /api/stations/{station_id}. 관리자/회원 관련 API 없음. 공개 조회용 로컬 개발 앱이며 운영 배포용 권한 보호는 구현하지 않았습니다.
