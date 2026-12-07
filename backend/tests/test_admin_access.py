from contextlib import closing
import json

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


def test_member_search_detail_creation_update_and_audit(database):
    payload = {
        "login_id": "new_rider", "display_name": "신규 회원", "email": "new@example.com",
        "phone": None, "password": "x" * 12, "password_confirm": "x" * 12,
    }
    profile = {"display_name": "변경된 이름", "email": "new@example.com", "phone": " 010-1234-5678 "}
    with TestClient(app) as manager, TestClient(app) as chief, TestClient(app) as regular:
        signed_in(manager, 2)
        signed_in(chief, 1)
        signed_in(regular, 4)
        assert regular.get("/api/admin/users/scoped").status_code == 403
        assert manager.get("/api/admin/users/4").status_code == 403
        assert manager.patch("/api/admin/users/4", json=profile).status_code == 403
        for term in ("rider_", "위임"):
            result = manager.get("/api/admin/users/scoped", params={"q": term, "role": "user", "active": "false"})
            assert [row["id"] for row in result.json()["users"]] == [3]
        assert [row["id"] for row in manager.get("/api/admin/users/scoped?q=rider_").json()["users"]] == [3]
        assert manager.get("/api/admin/users/3").json()["email"] == "rider3@example.com"
        assert manager.post("/api/admin/users", json={**payload, "role": "super_admin"}).status_code == 400
        assert manager.post("/api/admin/users", json={**payload, "password": "x"}).status_code == 400
        assert manager.post("/api/admin/users", json=payload, headers={"X-CSRF-Token": ""}).status_code == 403
        created = manager.post("/api/admin/users", json=payload)
        assert created.status_code == 201
        member = created.json()
        assert (member["role"], member["manager_id"], member["registration_source"]) == ("user", 2, "admin")
        assert "password_hash" not in member
        assert manager.post("/api/admin/users", json=payload).status_code == 409
        path = f"/api/admin/users/{member['id']}"
        assert manager.patch(path, json={**profile, "active": False}).status_code == 400
        assert manager.patch(path, json={**profile, "email": "outside@example.com"}).status_code == 409
        assert manager.patch(path, json=profile).status_code == 200
        assert manager.get(path).json()["phone"] == "01012345678"
        assert manager.get("/api/admin/audit").status_code == 403
        audit = chief.get("/api/admin/audit").json()["events"]
        assert [row["action"] for row in audit] == ["user_profile_updated", "user_created"]
        assert all(row["actor_id"] == 2 and row["target_user_id"] == member["id"] for row in audit)
        assert json.loads(audit[0]["new_value"]) == {"display_name": "변경된 이름", "phone": "01012345678"}
        assert "password" not in audit[1]["new_value"]
        with database.begin() as conn:
            conn.execute(text("UPDATE role_menu_permissions SET can_create=0,can_update=0 WHERE role_code='admin' AND menu_id=4"))
        assert manager.post("/api/admin/users", json=payload).status_code == 403
        assert manager.patch(path, json=profile).status_code == 403
        assert manager.patch(path + "/active", json={"active": False}).status_code == 403
        assert manager.get(path).status_code == 200
        with database.begin() as conn:
            conn.execute(text("UPDATE role_menu_permissions SET can_read=0 WHERE role_code='admin' AND menu_id=4"))
        assert manager.get(path).status_code == 403
        assert manager.get("/api/admin/users/scoped").status_code == 403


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
