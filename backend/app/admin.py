import json
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import BaseModel, ConfigDict, EmailStr, Field
from sqlalchemy import bindparam, text
from sqlalchemy.exc import IntegrityError

from .auth import PUBLIC, Profile, Register, analysis_user, current, csrf, fail, insert_member, profile_values, registration_values
from .database import get_engine, settings

def no_store(response: Response):
    response.headers["Cache-Control"] = "no-store"


router = APIRouter(prefix="/api/admin", tags=["관리자 권한"], dependencies=[Depends(no_store)])

ROLE_LABELS = {
    "super_admin": "최고관리자",
    "middle_admin": "중간관리자",
    "admin": "일반 관리자",
    "user": "사용자",
}
ROLE_RANK = {"super_admin": 0, "middle_admin": 1, "admin": 2, "user": 3}
Role = Literal["super_admin", "middle_admin", "admin", "user"]
PUBLIC_MENUS = {"dashboard": "대시보드", "stations": "대여소 조회", "comparison": "기간 비교"}
PERMISSION_FIELDS = (
    "can_access",
    "can_read",
    "can_create",
    "can_update",
    "can_download",
    "can_apply_file",
)


class MenuUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str | None = Field(default=None, min_length=1, max_length=100)
    sort_order: int | None = None
    active: bool | None = None


class RoleMenuUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    can_access: bool
    can_read: bool
    can_create: bool
    can_update: bool
    can_download: bool
    can_apply_file: bool


class UserRoleUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    role: Role


class UserScopeUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    manager_id: int | None


class UserActiveUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    active: bool


class MemberUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    display_name: str | None = Field(default=None, max_length=100)
    email: EmailStr | None = None
    phone: str | None = Field(default=None, max_length=40)


def require_super_admin(user):
    if user["role"] != "super_admin":
        fail(403, "FORBIDDEN", "최고관리자 권한이 필요합니다")
    return user


def require_admin(user):
    if user["role"] not in {"super_admin", "middle_admin", "admin"}:
        fail(403, "FORBIDDEN", "관리자 권한이 필요합니다")
    return user


def check_permission(conn, role, menu_code, action):
    row = conn.execute(
        text(
            "SELECT menus.active, role_menu_permissions.* "
            "FROM menus JOIN role_menu_permissions ON role_menu_permissions.menu_id=menus.id "
            "WHERE menus.code=:code AND role_menu_permissions.role_code=:role"
        ),
        {"code": menu_code, "role": role},
    ).mappings().first()
    if not row or not row["active"] or not row["can_access"] or not row[action]:
        fail(403, "FORBIDDEN", "메뉴 또는 기능 권한이 없습니다")


def check_analysis_permission(menu_code, user):
    if user is None and not settings.db_url and settings.data_source == "csv":
        return
    with get_engine().connect() as conn:
        if user is not None:
            check_permission(conn, user["role"], menu_code, "can_read")
        elif not conn.execute(
            text("SELECT active FROM menus WHERE code=:code"), {"code": menu_code}
        ).scalar_one_or_none():
            fail(403, "FORBIDDEN", "사용할 수 없는 분석 메뉴입니다")


menu_router = APIRouter(prefix="/api", tags=["메뉴"])


@menu_router.get("/menus")
def visible_menus(response: Response, user=Depends(analysis_user)):
    response.headers["Cache-Control"] = "no-store"
    if user is None and not settings.db_url and settings.data_source == "csv":
        return {"menus": [
            {"code": code, "name": name, "can_read": True} for code, name in PUBLIC_MENUS.items()
        ]}

    with get_engine().connect() as conn:
        rows = conn.execute(
            text(
                "SELECT m.code,m.name,p.can_access,p.can_read,p.can_create,p.can_update,"
                "p.can_download,p.can_apply_file FROM menus m LEFT JOIN role_menu_permissions p "
                "ON p.menu_id=m.id AND p.role_code=:role WHERE m.active=1 ORDER BY m.sort_order,m.code"
            ),
            {"role": user["role"] if user else None},
        ).mappings().all()
    menus = []
    for row in rows:
        code = row["code"]
        if user is None:
            if code in PUBLIC_MENUS:
                menus.append({"code": code, "name": row["name"], "can_read": True})
            continue
        if not row["can_access"]:
            continue
        if code == "admin_permissions" and user["role"] != "super_admin":
            continue
        if code == "admin_members" and user["role"] == "user":
            continue
        menus.append({"code": code, "name": row["name"], **{
            field: bool(row[field]) for field in PERMISSION_FIELDS
        }})
    return {"menus": menus, "role": user["role"] if user else None}


def add_audit(conn, actor_id, action, *, target_user_id=None, target_role=None, menu_code=None,
              function_code=None, old_value=None, new_value=None):
    conn.execute(
        text(
            "INSERT INTO admin_audit_log "
            "(actor_id,target_user_id,action,target_role,menu_code,function_code,old_value,new_value) "
            "VALUES (:actor,:target,:action,:role,:menu,:function,:old,:new)"
        ),
        {
            "actor": actor_id,
            "target": target_user_id,
            "action": action,
            "role": target_role,
            "menu": menu_code,
            "function": function_code,
            "old": json.dumps(old_value, ensure_ascii=False) if old_value is not None else None,
            "new": json.dumps(new_value, ensure_ascii=False) if new_value is not None else None,
        },
    )


def managed_user_ids(conn, manager_id):
    rows = conn.execute(text("SELECT id, manager_id FROM users WHERE manager_id IS NOT NULL")).all()
    children = {}
    for user_id, parent_id in rows:
        children.setdefault(parent_id, []).append(user_id)

    managed = set()
    pending = list(children.get(manager_id, []))
    while pending:
        user_id = pending.pop()
        if user_id in managed:
            continue
        managed.add(user_id)
        pending.extend(children.get(user_id, []))
    return managed


def can_manage_target(conn, actor, target):
    if actor["id"] == target["id"]:
        return False
    if actor["role"] == "super_admin":
        return True
    if actor["role"] not in {"middle_admin", "admin"}:
        return False
    if target["role"] not in ROLE_RANK or ROLE_RANK[target["role"]] <= ROLE_RANK[actor["role"]]:
        return False
    return target["id"] in managed_user_ids(conn, actor["id"])


def active_super_admins_for_update(conn):
    return conn.execute(
        text("SELECT id FROM users WHERE role='super_admin' AND active=1 ORDER BY id FOR UPDATE")
    ).all()


def lock_admin_mutation(conn):
    # Serialize role, status, and deletion changes before locking target users.
    locked = conn.execute(text("SELECT id FROM admin_guard WHERE id=1 FOR UPDATE")).scalar_one_or_none()
    if locked is None:
        fail(503, "ADMIN_SCHEMA_REQUIRED", "관리자 DB 구조를 먼저 적용해야 합니다")


def reject_last_super_admin_change(conn, target, *, role=None, active=None, deleting=False):
    removes_super_admin = target["role"] == "super_admin" and target["active"] and (
        (role is not None and role != "super_admin") or active is False or deleting
    )
    if removes_super_admin and len(active_super_admins_for_update(conn)) <= 1:
        fail(409, "LAST_SUPER_ADMIN", "마지막 활성 최고관리자는 역할을 변경하거나 비활성화·삭제할 수 없습니다")


def require_member_permission(conn, actor, action):
    check_permission(conn, actor["role"], "admin_members", action)


@router.get("/settings")
def get_settings(user=Depends(current)):
    require_super_admin(user)
    with get_engine().connect() as conn:
        check_permission(conn, user["role"], "admin_permissions", "can_read")
        menus = [dict(row) for row in conn.execute(text("SELECT id,code,name,sort_order,active FROM menus ORDER BY sort_order,code")).mappings()]
        permissions = [
            dict(row)
            for row in conn.execute(
                text(
                    "SELECT role_code,menu_id,can_access,can_read,can_create,can_update,can_download,can_apply_file "
                    "FROM role_menu_permissions"
                )
            ).mappings()
        ]
    by_menu = {menu["id"]: {} for menu in menus}
    for permission in permissions:
        by_menu[permission["menu_id"]][permission["role_code"]] = {
            field: bool(permission[field]) for field in PERMISSION_FIELDS
        }
    return {
        "roles": [{"code": role, "name": name} for role, name in ROLE_LABELS.items()],
        "menus": [
            {**menu, "active": bool(menu["active"]), "permissions": by_menu[menu["id"]]}
            for menu in menus
        ],
    }


@router.patch("/menus/{menu_code}")
def update_menu(menu_code: str, body: MenuUpdate, user=Depends(csrf)):
    require_super_admin(user)
    changes = body.model_dump(exclude_unset=True)
    if not changes:
        fail(400, "INVALID_INPUT", "변경할 메뉴 정보를 입력하세요")
    if any(value is None for value in changes.values()):
        fail(400, "INVALID_INPUT", "메뉴 설정값은 비워둘 수 없습니다")
    if menu_code == "admin_permissions" and changes.get("active") is False:
        fail(409, "REQUIRED_MENU", "권한·메뉴 관리 메뉴는 비활성화할 수 없습니다")

    with get_engine().begin() as conn:
        check_permission(conn, user["role"], "admin_permissions", "can_update")
        old = conn.execute(
            text("SELECT name,sort_order,active FROM menus WHERE code=:code FOR UPDATE"),
            {"code": menu_code},
        ).mappings().first()
        if not old:
            raise HTTPException(404, {"code": "NOT_FOUND", "message": "메뉴를 찾을 수 없습니다"})
        conn.execute(
            text("UPDATE menus SET name=:name,sort_order=:sort_order,active=:active WHERE code=:code"),
            {
                "code": menu_code,
                "name": changes.get("name", old["name"]),
                "sort_order": changes.get("sort_order", old["sort_order"]),
                "active": changes.get("active", old["active"]),
            },
        )
        new = {key: changes.get(key, old[key]) for key in ("name", "sort_order", "active")}
        add_audit(conn, user["id"], "menu_updated", menu_code=menu_code, old_value=dict(old), new_value=new)
    return {"code": menu_code, **new}


@router.put("/roles/{role_code}/menus/{menu_code}")
def update_role_menu(role_code: str, menu_code: str, body: RoleMenuUpdate, user=Depends(csrf)):
    require_super_admin(user)
    if role_code not in ROLE_LABELS:
        raise HTTPException(404, {"code": "NOT_FOUND", "message": "역할을 찾을 수 없습니다"})
    if (role_code == "super_admin" and menu_code == "admin_permissions"
            and not (body.can_access and body.can_read and body.can_update)):
        fail(409, "REQUIRED_MENU", "최고관리자의 권한·메뉴 관리 접근·조회·수정 권한은 유지해야 합니다")

    with get_engine().begin() as conn:
        check_permission(conn, user["role"], "admin_permissions", "can_update")
        menu = conn.execute(text("SELECT id FROM menus WHERE code=:code"), {"code": menu_code}).first()
        if not menu:
            raise HTTPException(404, {"code": "NOT_FOUND", "message": "메뉴를 찾을 수 없습니다"})
        old = conn.execute(
            text(
                "SELECT can_access,can_read,can_create,can_update,can_download,can_apply_file "
                "FROM role_menu_permissions WHERE role_code=:role AND menu_id=:menu FOR UPDATE"
            ),
            {"role": role_code, "menu": menu.id},
        ).mappings().first()
        if not old:
            fail(409, "PERMISSION_MISSING", "역할 권한 설정이 없습니다")
        values = body.model_dump()
        conn.execute(
            text(
                "UPDATE role_menu_permissions SET can_access=:can_access,can_read=:can_read,"
                "can_create=:can_create,can_update=:can_update,can_download=:can_download,"
                "can_apply_file=:can_apply_file WHERE role_code=:role AND menu_id=:menu"
            ),
            {**values, "role": role_code, "menu": menu.id},
        )
        add_audit(
            conn,
            user["id"],
            "role_menu_updated",
            target_role=role_code,
            menu_code=menu_code,
            old_value={key: bool(old[key]) for key in PERMISSION_FIELDS},
            new_value=values,
        )
    return {"role": role_code, "menu": menu_code, **values}


@router.get("/users/scoped")
def get_scoped_users(
    q: str = Query(default="", max_length=100),
    role: Role | None = None,
    active: bool | None = None,
    user=Depends(current),
):
    require_admin(user)
    with get_engine().connect() as conn:
        require_member_permission(conn, user, "can_read")
        conditions = []
        params = {}
        bindings = []
        if user["role"] != "super_admin":
            allowed_ids = managed_user_ids(conn, user["id"]) - {user["id"]}
            if not allowed_ids:
                return {"users": []}
            conditions.extend(("id IN :ids", "role IN :roles"))
            params["ids"] = sorted(allowed_ids)
            params["roles"] = [key for key, rank in ROLE_RANK.items() if rank > ROLE_RANK[user["role"]]]
            bindings.extend((bindparam("ids", expanding=True), bindparam("roles", expanding=True)))
        if q.strip():
            escaped = q.strip().replace("!", "!!").replace("%", "!%").replace("_", "!_")
            params["q"] = f"%{escaped}%"
            conditions.append("(login_id LIKE :q ESCAPE '!' OR display_name LIKE :q ESCAPE '!')")
        if role is not None:
            conditions.append("role=:role")
            params["role"] = role
        if active is not None:
            conditions.append("active=:active")
            params["active"] = active
        clause = " WHERE " + " AND ".join(conditions) if conditions else ""
        query = text("SELECT id,login_id,display_name,role,active,manager_id FROM users" + clause + " ORDER BY id")
        rows = conn.execute(query.bindparams(*bindings), params).mappings()
        return {"users": [{**dict(row), "active": bool(row["active"])} for row in rows]}


def member_details(conn, target_id, *, for_update=False):
    query = f"SELECT {PUBLIC}, manager_id FROM users WHERE id=:id"
    row = conn.execute(text(query + (" FOR UPDATE" if for_update else "")), {"id": target_id}).mappings().first()
    if row is None:
        fail(404, "NOT_FOUND", "회원을 찾을 수 없습니다")
    return {**row, "active": bool(row["active"])}


@router.get("/users/{target_id}")
def get_member(target_id: int, user=Depends(current)):
    require_admin(user)
    with get_engine().connect() as conn:
        require_member_permission(conn, user, "can_read")
        target = member_details(conn, target_id)
        if user["role"] != "super_admin" and not can_manage_target(conn, user, target):
            fail(403, "OUT_OF_SCOPE", "위임 범위 밖의 회원은 조회할 수 없습니다")
        return target


@router.post("/users", status_code=201)
def create_member(body: Register, user=Depends(csrf)):
    require_admin(user)
    try:
        with get_engine().begin() as conn:
            lock_admin_mutation(conn)
            require_member_permission(conn, user, "can_create")
            values = registration_values(body)
            target_id = insert_member(conn, values, manager_id=user["id"], source="admin")
            target = member_details(conn, target_id)
            add_audit(
                conn, user["id"], "user_created", target_user_id=target_id, target_role="user",
                menu_code="admin_members", function_code="can_create",
                new_value={key: target[key] for key in ("login_id", "role", "manager_id", "registration_source")},
            )
    except IntegrityError:
        fail(409, "DUPLICATE", "아이디 또는 이메일이 이미 사용 중입니다")
    return target


@router.patch("/users/{target_id}")
def update_member(target_id: int, body: MemberUpdate, user=Depends(csrf)):
    require_admin(user)
    try:
        with get_engine().begin() as conn:
            lock_admin_mutation(conn)
            require_member_permission(conn, user, "can_update")
            target = member_details(conn, target_id, for_update=True)
            if not can_manage_target(conn, user, target):
                fail(403, "OUT_OF_SCOPE", "위임 범위 밖의 회원 정보는 수정할 수 없습니다")
            changes = body.model_dump(exclude_unset=True)
            if not changes:
                fail(400, "INVALID_INPUT", "변경할 회원 정보를 입력하세요")
            for field in ("display_name", "email"):
                if field in changes and changes[field] is None:
                    fail(400, "INVALID_INPUT", "필수 회원 정보를 입력하세요", field)
            merged = {key: changes.get(key, target[key]) for key in ("display_name", "email", "phone")}
            normalized = profile_values(Profile(**merged))
            values = {key: normalized[key] for key in changes}
            old = {key: target[key] for key in values if target[key] != values[key]}
            if old:
                conn.execute(
                    text("UPDATE users SET display_name=:display_name,email=:email,phone=:phone WHERE id=:id"),
                    dict(normalized, id=target_id),
                )
                add_audit(
                    conn, user["id"], "user_profile_updated", target_user_id=target_id, target_role=target["role"],
                    menu_code="admin_members", function_code="can_update", old_value=old,
                    new_value={key: values[key] for key in old},
                )
    except IntegrityError:
        fail(409, "DUPLICATE", "이미 사용 중인 이메일입니다", "email")
    return {"id": target_id, **values}


@router.patch("/users/{target_id}/role")
def update_user_role(target_id: int, body: UserRoleUpdate, user=Depends(csrf)):
    require_admin(user)
    with get_engine().begin() as conn:
        lock_admin_mutation(conn)
        require_member_permission(conn, user, "can_update")
        target = conn.execute(
            text("SELECT id,role,active,manager_id FROM users WHERE id=:id FOR UPDATE"), {"id": target_id}
        ).mappings().first()
        if not target:
            raise HTTPException(404, {"code": "NOT_FOUND", "message": "회원을 찾을 수 없습니다"})
        reject_last_super_admin_change(conn, target, role=body.role)
        if not can_manage_target(conn, user, target):
            fail(403, "OUT_OF_SCOPE", "위임 범위 밖의 회원 권한은 변경할 수 없습니다")
        if user["role"] != "super_admin" and ROLE_RANK[body.role] <= ROLE_RANK[user["role"]]:
            fail(403, "ROLE_OUT_OF_SCOPE", "동급 또는 상위 역할을 부여할 수 없습니다")
        invalid_child_count = conn.execute(
            text("SELECT COUNT(*) FROM users WHERE manager_id=:id AND role IN :roles").bindparams(
                bindparam("roles", expanding=True)
            ),
            {
                "id": target_id,
                "roles": [role for role, rank in ROLE_RANK.items() if rank <= ROLE_RANK[body.role]],
            },
        ).scalar_one()
        if invalid_child_count:
            fail(409, "MANAGED_USERS_EXIST", "하위 관리자의 역할을 먼저 조정하거나 다른 관리자에게 위임해야 합니다")
        manager_id = target["manager_id"]
        if manager_id is not None:
            manager = conn.execute(
                text("SELECT role,active FROM users WHERE id=:id FOR UPDATE"), {"id": manager_id}
            ).mappings().first()
            if not manager or not manager["active"] or ROLE_RANK.get(manager["role"], 0) >= ROLE_RANK[body.role]:
                manager_id = None if user["role"] == "super_admin" else user["id"]
        elif user["role"] != "super_admin":
            manager_id = user["id"]
        conn.execute(
            text("UPDATE users SET role=:role,manager_id=:manager_id WHERE id=:id"),
            {"role": body.role, "manager_id": manager_id, "id": target_id},
        )
        add_audit(
            conn,
            user["id"],
            "user_role_updated",
            target_user_id=target_id,
            target_role=body.role,
            old_value={"role": target["role"], "manager_id": target["manager_id"]},
            new_value={"role": body.role, "manager_id": manager_id},
        )
    return {"id": target_id, "role": body.role, "manager_id": manager_id}


@router.patch("/users/{target_id}/scope")
def update_user_scope(target_id: int, body: UserScopeUpdate, user=Depends(csrf)):
    require_admin(user)
    with get_engine().begin() as conn:
        lock_admin_mutation(conn)
        require_member_permission(conn, user, "can_update")
        target = conn.execute(
            text("SELECT id,role,manager_id FROM users WHERE id=:id FOR UPDATE"), {"id": target_id}
        ).mappings().first()
        if not target:
            raise HTTPException(404, {"code": "NOT_FOUND", "message": "회원을 찾을 수 없습니다"})
        if target["role"] == "super_admin" or not can_manage_target(conn, user, target):
            fail(403, "OUT_OF_SCOPE", "위임 범위 밖의 회원 관리 범위는 변경할 수 없습니다")

        manager_id = body.manager_id
        if manager_id is not None:
            manager = conn.execute(
                text("SELECT id,role,active FROM users WHERE id=:id FOR UPDATE"), {"id": manager_id}
            ).mappings().first()
            if not manager or not manager["active"] or manager["role"] not in {"super_admin", "middle_admin", "admin"}:
                fail(400, "INVALID_SCOPE", "활성 관리자 계정을 지정해야 합니다", "manager_id")
            if (
                manager["id"] == target_id
                or manager["id"] in managed_user_ids(conn, target_id)
                or ROLE_RANK[manager["role"]] >= ROLE_RANK[target["role"]]
            ):
                fail(400, "INVALID_SCOPE", "회원보다 상위 역할의 관리자를 지정해야 합니다", "manager_id")
            if user["role"] != "super_admin":
                if manager["id"] != user["id"] and manager["id"] not in managed_user_ids(conn, user["id"]):
                    fail(403, "OUT_OF_SCOPE", "위임 범위 밖의 관리자에게 권한을 위임할 수 없습니다")
        elif user["role"] != "super_admin":
            fail(403, "OUT_OF_SCOPE", "최고관리자 전체 범위로 변경할 수 없습니다")

        conn.execute(
            text("UPDATE users SET manager_id=:manager_id WHERE id=:id"),
            {"manager_id": manager_id, "id": target_id},
        )
        add_audit(
            conn,
            user["id"],
            "user_scope_updated",
            target_user_id=target_id,
            target_role=target["role"],
            old_value={"manager_id": target["manager_id"]},
            new_value={"manager_id": manager_id},
        )
    return {"id": target_id, "manager_id": manager_id}


@router.patch("/users/{target_id}/active")
def update_user_active(target_id: int, body: UserActiveUpdate, user=Depends(csrf)):
    require_admin(user)
    with get_engine().begin() as conn:
        lock_admin_mutation(conn)
        require_member_permission(conn, user, "can_update")
        target = conn.execute(
            text("SELECT id,role,active,manager_id FROM users WHERE id=:id FOR UPDATE"), {"id": target_id}
        ).mappings().first()
        if not target:
            raise HTTPException(404, {"code": "NOT_FOUND", "message": "회원을 찾을 수 없습니다"})
        reject_last_super_admin_change(conn, target, active=body.active)
        if not can_manage_target(conn, user, target):
            fail(403, "OUT_OF_SCOPE", "위임 범위 밖의 회원 상태는 변경할 수 없습니다")
        conn.execute(
            text("UPDATE users SET active=:active WHERE id=:id"), {"active": body.active, "id": target_id}
        )
        if not body.active:
            conn.execute(
                text("UPDATE sessions SET revoked_at=NOW() WHERE user_id=:id AND revoked_at IS NULL"),
                {"id": target_id},
            )
        add_audit(
            conn,
            user["id"],
            "user_active_updated",
            target_user_id=target_id,
            target_role=target["role"],
            old_value={"active": bool(target["active"])},
            new_value={"active": body.active},
        )
    return {"id": target_id, "active": body.active}


@router.delete("/users/{target_id}")
def delete_user(target_id: int, user=Depends(csrf)):
    require_admin(user)
    with get_engine().begin() as conn:
        lock_admin_mutation(conn)
        require_member_permission(conn, user, "can_update")
        target = conn.execute(
            text("SELECT id,role,active,manager_id FROM users WHERE id=:id FOR UPDATE"), {"id": target_id}
        ).mappings().first()
        if not target:
            raise HTTPException(404, {"code": "NOT_FOUND", "message": "회원을 찾을 수 없습니다"})
        reject_last_super_admin_change(conn, target, deleting=True)
        if not can_manage_target(conn, user, target):
            fail(403, "OUT_OF_SCOPE", "위임 범위 밖의 회원은 삭제할 수 없습니다")
        child_count = conn.execute(
            text("SELECT COUNT(*) FROM users WHERE manager_id=:id"), {"id": target_id}
        ).scalar_one()
        if child_count:
            fail(409, "MANAGED_USERS_EXIST", "하위 회원의 위임 범위를 먼저 변경해야 합니다")

        conn.execute(text("DELETE FROM sessions WHERE user_id=:id"), {"id": target_id})
        add_audit(
            conn,
            user["id"],
            "user_deleted",
            target_user_id=target_id,
            target_role=target["role"],
            old_value={"role": target["role"], "active": bool(target["active"]), "manager_id": target["manager_id"]},
        )
        conn.execute(text("DELETE FROM users WHERE id=:id"), {"id": target_id})
    return {"id": target_id, "deleted": True}


@router.get("/audit")
def get_admin_audit(user=Depends(current)):
    require_super_admin(user)
    with get_engine().connect() as conn:
        check_permission(conn, user["role"], "admin_permissions", "can_read")
        rows = conn.execute(
            text(
                "SELECT id,actor_id,target_user_id,action,target_role,menu_code,function_code,"
                "old_value,new_value,created_at FROM admin_audit_log ORDER BY id DESC LIMIT 100"
            )
        ).mappings()
        return {"events": [dict(row) for row in rows]}
