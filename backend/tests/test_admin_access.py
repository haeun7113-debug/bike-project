from contextlib import closing

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, text
from sqlalchemy.pool import StaticPool

from app import admin, auth
from app.database import settings
from app.main import app


@pytest.fixture
def database(monkeypatch):
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    @event.listens_for(engine, "connect")
    def session_time(connection, _):
        connection.create_function("NOW", 0, lambda: "2026-06-01 00:00:00")

    @event.listens_for(engine, "before_cursor_execute", retval=True)
    def sqlite_lock_clause(_, __, statement, parameters, context, executemany):
        statement = statement.replace("DATE_ADD(NOW(),INTERVAL 8 HOUR)", "datetime(NOW(), '+8 hours')")
        return statement.removesuffix(" FOR UPDATE"), parameters

    monkeypatch.setattr(settings, "db_url", "configured")
    monkeypatch.setattr(settings, "data_source", "csv")
    monkeypatch.setattr(settings, "cookie_secure", False)
    monkeypatch.setattr(admin, "get_engine", lambda: engine)
    monkeypatch.setattr(auth, "get_engine", lambda: engine)
    schema = """
        CREATE TABLE users (
            id INTEGER PRIMARY KEY, login_id TEXT UNIQUE, display_name TEXT, email TEXT UNIQUE,
            phone TEXT, password_hash TEXT, role TEXT, active BOOLEAN DEFAULT 1, manager_id INTEGER,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP, registration_source TEXT DEFAULT 'self'
        );
        CREATE TABLE sessions (token_hash TEXT PRIMARY KEY, user_id INTEGER, csrf_token TEXT,
            expires_at TEXT, revoked_at TEXT);
        CREATE TABLE menus (id INTEGER PRIMARY KEY, code TEXT UNIQUE, name TEXT, sort_order INTEGER, active BOOLEAN);
        CREATE TABLE role_menu_permissions (
            role_code TEXT, menu_id INTEGER, can_access BOOLEAN, can_read BOOLEAN, can_create BOOLEAN,
            can_update BOOLEAN, can_download BOOLEAN, can_apply_file BOOLEAN, PRIMARY KEY (role_code, menu_id)
        );
        CREATE TABLE admin_guard (id INTEGER PRIMARY KEY);
        CREATE TABLE admin_audit_log (
            id INTEGER PRIMARY KEY, actor_id INTEGER, target_user_id INTEGER, action TEXT, target_role TEXT,
            menu_code TEXT, function_code TEXT, old_value TEXT, new_value TEXT, created_at TEXT DEFAULT CURRENT_TIMESTAMP
        );
        INSERT INTO admin_guard VALUES (1);
        INSERT INTO users (id,login_id,display_name,email,role,active,manager_id) VALUES
            (1,'chief','최고 관리자','chief@example.com','super_admin',1,NULL),
            (2,'manager','담당 관리자','manager@example.com','admin',1,1),
            (3,'rider_03','위임 회원','rider3@example.com','user',0,2),
            (4,'outside','다른 회원','outside@example.com','user',1,1),
            (5,'riderX05','활성 회원','rider5@example.com','user',1,2);
        INSERT INTO menus VALUES
            (1,'dashboard','운영 현황',20,1), (2,'stations','대여소 현황',10,1),
            (3,'comparison','기간 비교',30,1), (4,'admin_members','회원 관리',40,1),
            (5,'admin_permissions','권한 관리',50,1);
        INSERT INTO role_menu_permissions
            SELECT 'super_admin', id, 1, 1, 1, 1, 1, 1 FROM menus;
        INSERT INTO role_menu_permissions
            SELECT 'admin', id, 1, 1, 1, 1, 0, 0 FROM menus WHERE id < 5;
        INSERT INTO role_menu_permissions
            SELECT 'user', id, 1, 1, 0, 0, 0, 0 FROM menus WHERE id < 4;
    """
    with closing(engine.raw_connection()) as raw:
        raw.driver_connection.executescript(schema)
    with engine.begin() as conn:
        for user_id in (1, 2, 4):
            conn.execute(
                text("INSERT INTO sessions VALUES (:token,:id,'csrf','2099-01-01 00:00:00',NULL)"),
                {"token": auth.digest(str(user_id)), "id": user_id},
            )
    yield engine
    engine.dispose()


def signed_in(client, user_id):
    client.cookies.set(auth.COOKIE, str(user_id))
    client.headers["X-CSRF-Token"] = "csrf"
    return client


def test_guest_navigation_uses_database_and_active_public_analysis(database):
    with TestClient(app) as client:
        response = client.get("/api/menus")
        assert response.status_code == 200
        assert [(row["code"], row["name"]) for row in response.json()["menus"]] == [
            ("stations", "대여소 현황"), ("dashboard", "운영 현황"), ("comparison", "기간 비교"),
        ]
        assert client.get("/api/analysis").status_code == 200
        assert client.get("/api/stations").status_code == 200
        assert client.get("/api/comparison").status_code == 200
        assert client.get("/api/admin/users/scoped").status_code == 401
        with database.begin() as conn:
            conn.execute(text("UPDATE menus SET active=0 WHERE code='stations'"))
        assert client.get("/api/stations").status_code == 403
        assert client.get("/api/stations/00102").status_code == 403
        assert client.get("/api/periods?menu=stations").status_code == 403
        assert "stations" not in [row["code"] for row in client.get("/api/menus").json()["menus"]]


def test_analysis_permissions_are_independent_and_revocation_uses_same_session(database):
    with TestClient(app) as client, TestClient(app) as chief:
        signed_in(client, 2)
        signed_in(chief, 1)
        result = client.get("/api/analysis")
        assert result.status_code == 200
        assert len(result.json()["stations"]) == 10
        assert client.get("/api/stations/00102").status_code == 200
        assert chief.patch("/api/admin/menus/stations", json={"name": "대여소 변경", "sort_order": 25}).status_code == 200
        menus = client.get("/api/menus").json()["menus"]
        assert [(row["code"], row["name"]) for row in menus[:2]] == [
            ("dashboard", "운영 현황"), ("stations", "대여소 변경"),
        ]
        rights = {field: True for field in admin.PERMISSION_FIELDS}
        rights["can_read"] = False
        assert chief.put("/api/admin/roles/admin/menus/stations", json=rights).status_code == 200
        for path in ("/api/stations", "/api/stations/00102", "/api/periods?menu=stations"):
            assert client.get(path).status_code == 403
        assert client.get("/api/analysis").status_code == 200
        assert client.get("/api/analysis?station=00102").status_code == 403
        assert client.get("/api/comparison").status_code == 200
        assert "stations" not in client.get("/api/comparison").json()
        rights["can_access"] = False
        rights["can_read"] = True
        assert chief.put("/api/admin/roles/admin/menus/dashboard", json=rights).status_code == 200
        assert client.get("/api/analysis?menu=comparison").status_code == 403
        assert client.get("/api/periods").status_code == 403
        assert client.get("/api/periods?menu=comparison").status_code == 200
        assert client.get("/api/admin/settings").status_code == 403
        assert chief.put("/api/admin/roles/super_admin/menus/admin_permissions", json=rights).status_code == 409
        assert chief.patch("/api/admin/users/1/active", json={"active": False}).status_code == 409


def test_member_search_and_detail_remain_available_within_scope(database):
    with TestClient(app) as manager:
        signed_in(manager, 2)
        assert manager.get("/api/admin/users/4").status_code == 403
        for term in ("rider_", "위임"):
            result = manager.get("/api/admin/users/scoped", params={"q": term, "role": "user", "active": "false"})
            assert [row["id"] for row in result.json()["users"]] == [3]
        assert [row["id"] for row in manager.get("/api/admin/users/scoped?q=rider_").json()["users"]] == [3]
        assert manager.get("/api/admin/users/3").json()["email"] == "rider3@example.com"
        menus = manager.get("/api/menus").json()["menus"]
        member_menu = next(menu for menu in menus if menu["code"] == "admin_members")
        assert member_menu["can_read"] and member_menu["can_update"]
        assert member_menu["can_create"] is False


def test_direct_signup_and_self_profile_update_remain_available(database):
    payload = {
        "login_id": "new_rider", "display_name": "신규 회원", "email": "new@example.com",
        "phone": None, "password": "x" * 12, "password_confirm": "x" * 12,
    }
    origin = {"Origin": "http://localhost:5173"}
    with TestClient(app) as chief, TestClient(app) as client:
        signed_in(chief, 1)
        assert chief.post("/api/admin/users", json=payload).status_code == 404
        assert client.post("/api/auth/register", headers=origin, json=payload).status_code == 201
        login = {key: payload[key] for key in ("login_id", "password")}
        registered = client.post("/api/auth/login", headers=origin, json=login).json()
        assert (registered["role"], registered["registration_source"]) == ("user", "self")
        token = client.get("/api/auth/csrf").json()["csrf_token"]
        profile = {"display_name": "  본인 이름 변경  ", "email": "new@example.com", "phone": "010-1234-5678"}
        updated = client.patch("/api/auth/me", json=profile, headers={"X-CSRF-Token": token})
        assert updated.status_code == 200
        assert updated.json()["display_name"] == "본인 이름 변경"
        assert updated.json()["phone"] == "01012345678"
        assert chief.get("/api/admin/audit").json()["events"] == []


def test_member_management_rejects_peers_superiors_and_outside_delegation(database):
    with database.begin() as conn:
        conn.execute(text("""
            INSERT INTO users (id,login_id,display_name,email,role,active,manager_id) VALUES
                (6,'middle','중간 관리자','middle@example.com','middle_admin',1,1),
                (7,'peer_admin','동급 일반 관리자','peer-admin@example.com','admin',1,2),
                (8,'peer_middle','동급 중간 관리자','peer-middle@example.com','middle_admin',1,6),
                (9,'peer_chief','동급 최고관리자','peer-chief@example.com','super_admin',1,NULL)
        """))
        conn.execute(text("UPDATE users SET manager_id=6 WHERE id=2"))
        conn.execute(text("""
            INSERT INTO role_menu_permissions
                SELECT 'middle_admin', menu_id, can_access, can_read, can_create,
                       can_update, can_download, can_apply_file
                FROM role_menu_permissions WHERE role_code='admin'
        """))
        conn.execute(text("INSERT INTO sessions VALUES (:token,6,'csrf','2099-01-01 00:00:00',NULL)"),
                     {"token": auth.digest("6")})

    with TestClient(app) as client:
        for actor, expected, blocked in (
            (1, {2, 3, 4, 5, 6, 7, 8}, (1, 9)),
            (6, {2, 3, 5, 7}, (1, 4, 6, 8)),
            (2, {3, 5}, (1, 2, 4, 6, 7)),
        ):
            signed_in(client, actor)
            listed = client.get("/api/admin/users/scoped").json()["users"]
            assert {member["id"] for member in listed} == expected
            for target in blocked:
                assert client.get(f"/api/admin/users/{target}").status_code == 403
            for target in expected | set(blocked):
                response = client.patch(f"/api/admin/users/{target}", json={
                    "display_name": "관리 화면에서 수정", "email": "changed@example.com", "phone": "01012345678",
                })
                assert response.status_code == 403
                assert response.json()["code"] == "PROFILE_SELF_ONLY"
            assert client.post("/api/admin/users", json={}).status_code == 404

        signed_in(client, 4)
        assert client.patch("/api/admin/users/3", json={"display_name": "다른 회원 변경"}).status_code == 403
        signed_in(client, 1)
        assert client.get("/api/admin/users/3").json()["display_name"] == "위임 회원"
        assert client.get("/api/admin/audit").json()["events"] == []
        assert client.patch("/api/admin/users/9/active", json={"active": False}).status_code == 403
        assert client.patch("/api/admin/users/3/active", json={"active": True}).status_code == 200
        assert client.get("/api/admin/users/3").json()["active"] is True


def test_member_detail_rechecks_menu_access_and_read_permissions(database):
    with TestClient(app) as manager, TestClient(app) as chief:
        signed_in(manager, 2)
        signed_in(chief, 1)
        path = "/api/admin/users/3"
        assert manager.get(path).status_code == 200
        rights = {field: True for field in admin.PERMISSION_FIELDS}
        permission_path = "/api/admin/roles/admin/menus/admin_members"
        for missing in ("can_update", "can_read", "can_access"):
            assert chief.put(permission_path, json={**rights, missing: False}).status_code == 200
            assert manager.get(path).status_code == (200 if missing == "can_update" else 403)
            assert manager.patch(path, json={"display_name": "열어 둔 화면에서 수정"}).status_code == 403

        assert chief.put(permission_path, json=rights).status_code == 200
        assert chief.patch("/api/admin/menus/admin_members", json={"active": False}).status_code == 200
        assert manager.get(path).status_code == 403


def test_member_edit_requires_valid_session_and_csrf(database):
    path = "/api/admin/users/3"
    payload = {"display_name": "변경 시도"}
    with TestClient(app) as client:
        signed_in(client, 2)
        before = client.get(path).json()
        del client.headers["X-CSRF-Token"]
        for headers in ({}, {"X-CSRF-Token": "mismatched-token"}):
            response = client.patch(path, json=payload, headers=headers)
            assert response.status_code == 403
            assert response.json()["code"] == "CSRF_INVALID"
        assert client.get(path).json() == before
        with database.begin() as conn:
            conn.execute(text("UPDATE sessions SET expires_at=NOW() WHERE user_id=2"))
        for token in ("2", "invalid-session"):
            client.cookies.set(auth.COOKIE, token)
            response = client.patch(path, json=payload, headers={"X-CSRF-Token": "csrf"})
            assert response.status_code == 401
            assert response.json()["code"] == "AUTH_REQUIRED"
            assert client.get(path).status_code == 401


def test_legacy_password_login_and_change_keep_existing_session_flow(database):
    with database.begin() as conn:
        conn.execute(text("UPDATE users SET password_hash=:hash WHERE id=4"), {"hash": auth.password_hash.hash("old")})
    origin = {"Origin": "http://localhost:5173"}
    with TestClient(app) as client:
        response = client.post("/api/auth/login", headers=origin, json={"login_id": "outside", "password": "old"})
        assert response.status_code == 200
        assert client.get("/api/auth/me").json()["id"] == 4
        csrf = client.get("/api/auth/csrf").json()["csrf_token"]
        update = {"current_password": "old", "new_password": "new", "password_confirm": "new"}
        assert client.post("/api/auth/password", json=update, headers={"X-CSRF-Token": csrf}).status_code == 400
        update.update(new_password="new" * 4, password_confirm="new" * 4)
        assert client.post("/api/auth/password", json=update, headers={"X-CSRF-Token": csrf}).status_code == 200
        assert client.post("/api/auth/logout", headers={"X-CSRF-Token": csrf}).status_code == 200
        assert client.post("/api/auth/login", headers=origin, json={"login_id": "outside", "password": "old"}).status_code == 401
        assert client.post(
            "/api/auth/login", headers=origin, json={"login_id": "outside", "password": "new" * 4},
        ).status_code == 200
