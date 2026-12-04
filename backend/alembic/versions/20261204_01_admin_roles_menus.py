"""Add delegated administrator scopes and menu permissions.

Revision ID: 20261204_01
Revises:
Create Date: 2026-12-04
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import mysql

revision = "20261204_01"
down_revision = None
branch_labels = None
depends_on = None


MENU_ROWS = [
    (1, "dashboard", "대시보드", 10, True),
    (2, "stations", "대여소 조회", 20, True),
    (3, "comparison", "기간 비교", 30, True),
    (4, "admin_members", "회원 관리", 40, True),
    (5, "admin_permissions", "권한·메뉴 관리", 50, True),
    (6, "data_upload", "집계 결과 업로드", 60, False),
    (7, "source_data", "원본 데이터 관리", 70, False),
    (8, "reallocation_requests", "점검 요청 관리", 80, False),
    (9, "favorites", "관심 대여소", 90, False),
    (10, "saved_conditions", "저장된 조회 조건", 100, False),
    (11, "error_download", "오류 CSV 다운로드", 110, False),
    (12, "faq", "FAQ", 120, False),
]
ROLE_CODES = ("super_admin", "middle_admin", "admin", "user")
PUBLIC_MENUS = {"dashboard", "stations", "comparison"}


def permission_values(role_code, menu_code):
    is_super = role_code == "super_admin"
    is_member_admin = role_code in {"middle_admin", "admin"} and menu_code == "admin_members"
    accessible = is_super or menu_code in PUBLIC_MENUS or is_member_admin
    return {
        "can_access": accessible,
        "can_read": accessible,
        "can_create": is_super or is_member_admin,
        "can_update": is_super or is_member_admin,
        "can_download": is_super or is_member_admin,
        "can_apply_file": is_super,
    }


def upgrade():
    op.add_column("users", sa.Column("manager_id", mysql.BIGINT(unsigned=True), nullable=True))
    op.create_foreign_key(
        "fk_users_manager",
        "users",
        "users",
        ["manager_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_table(
        "admin_guard",
        sa.Column("id", mysql.TINYINT(unsigned=True), primary_key=True),
        mysql_engine="InnoDB",
        mysql_charset="utf8mb4",
    )
    op.execute("INSERT INTO admin_guard (id) VALUES (1)")
    op.create_table(
        "menus",
        sa.Column("id", mysql.INTEGER(unsigned=True), primary_key=True, autoincrement=True),
        sa.Column("code", sa.String(60), nullable=False, unique=True),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("sort_order", sa.Integer(), nullable=False),
        sa.Column("active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.text("CURRENT_TIMESTAMP")),
        sa.Column(
            "updated_at",
            sa.DateTime(),
            nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP"),
        ),
        mysql_engine="InnoDB",
        mysql_charset="utf8mb4",
    )
    op.create_table(
        "role_menu_permissions",
        sa.Column("role_code", sa.String(30), primary_key=True),
        sa.Column("menu_id", mysql.INTEGER(unsigned=True), primary_key=True),
        sa.Column("can_access", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("can_read", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("can_create", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("can_update", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("can_download", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("can_apply_file", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.ForeignKeyConstraint(["menu_id"], ["menus.id"], name="fk_role_menu_permissions_menu", ondelete="CASCADE"),
        sa.Index("ix_role_menu_permissions_menu", "menu_id"),
        mysql_engine="InnoDB",
        mysql_charset="utf8mb4",
    )
    op.create_table(
        "admin_audit_log",
        sa.Column("id", mysql.BIGINT(unsigned=True), primary_key=True, autoincrement=True),
        sa.Column("actor_id", mysql.BIGINT(unsigned=True), nullable=True),
        sa.Column("target_user_id", mysql.BIGINT(unsigned=True), nullable=True),
        sa.Column("action", sa.String(40), nullable=False),
        sa.Column("target_role", sa.String(30), nullable=True),
        sa.Column("menu_code", sa.String(60), nullable=True),
        sa.Column("function_code", sa.String(30), nullable=True),
        sa.Column("old_value", sa.Text(), nullable=True),
        sa.Column("new_value", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.text("CURRENT_TIMESTAMP")),
        sa.ForeignKeyConstraint(["actor_id"], ["users.id"], name="fk_admin_audit_actor", ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["target_user_id"], ["users.id"], name="fk_admin_audit_target", ondelete="SET NULL"),
        sa.Index("ix_admin_audit_created_at", "created_at"),
        sa.Index("ix_admin_audit_target", "target_user_id"),
        mysql_engine="InnoDB",
        mysql_charset="utf8mb4",
    )

    menus = sa.table(
        "menus",
        sa.column("id", sa.Integer()),
        sa.column("code", sa.String()),
        sa.column("name", sa.String()),
        sa.column("sort_order", sa.Integer()),
        sa.column("active", sa.Boolean()),
    )
    op.bulk_insert(
        menus,
        [dict(id=menu_id, code=code, name=name, sort_order=order, active=active)
         for menu_id, code, name, order, active in MENU_ROWS],
    )

    menu_ids = {code: menu_id for menu_id, code, _, _, _ in MENU_ROWS}
    permissions = sa.table(
        "role_menu_permissions",
        sa.column("role_code", sa.String()),
        sa.column("menu_id", sa.Integer()),
        sa.column("can_access", sa.Boolean()),
        sa.column("can_read", sa.Boolean()),
        sa.column("can_create", sa.Boolean()),
        sa.column("can_update", sa.Boolean()),
        sa.column("can_download", sa.Boolean()),
        sa.column("can_apply_file", sa.Boolean()),
    )
    op.bulk_insert(
        permissions,
        [
            dict(role_code=role, menu_id=menu_ids[code], **permission_values(role, code))
            for role in ROLE_CODES
            for _, code, _, _, _ in MENU_ROWS
        ],
    )


def downgrade():
    op.drop_table("admin_audit_log")
    op.drop_table("role_menu_permissions")
    op.drop_table("menus")
    op.drop_table("admin_guard")
    op.drop_constraint("fk_users_manager", "users", type_="foreignkey")
    op.drop_column("users", "manager_id")
