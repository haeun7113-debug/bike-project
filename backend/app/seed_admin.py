import getpass
import re

from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from .admin import lock_admin_mutation
from .auth import MAX_PASSWORD_LENGTH, MIN_PASSWORD_LENGTH, Profile, password_hash, profile_values
from .database import get_engine


def main():
    with get_engine().connect() as conn:
        existing = conn.execute(
            text("SELECT COUNT(*) FROM users WHERE role='super_admin'"),
        ).scalar_one()
    if existing:
        print("최고관리자 계정이 이미 있습니다. 기존 계정은 변경하지 않았습니다.")
        return

    login_id = input("최초 최고관리자 아이디: ").strip()
    if not re.fullmatch(r"[A-Za-z0-9_.-]{3,64}", login_id):
        raise ValueError("아이디는 영문·숫자·_.- 3~64자여야 합니다.")

    profile = Profile(
        display_name=input("표시 이름: "),
        email=input("이메일: "),
        phone=input("전화번호 (선택): ") or None,
    )
    values = profile_values(profile)
    password = getpass.getpass("최초 최고관리자 비밀번호: ")
    confirmation = getpass.getpass("비밀번호 확인: ")
    if not MIN_PASSWORD_LENGTH <= len(password) <= MAX_PASSWORD_LENGTH:
        raise ValueError(f"비밀번호는 {MIN_PASSWORD_LENGTH}~{MAX_PASSWORD_LENGTH}자여야 합니다.")
    if password != confirmation:
        raise ValueError("비밀번호 확인이 일치하지 않습니다.")

    password_digest = password_hash.hash(password)
    connection = get_engine().connect()
    lock_name = "bike_db_seed_super_admin"
    locked = connection.execute(text("SELECT GET_LOCK(:name,10)"), {"name": lock_name}).scalar_one()
    connection.commit()
    if locked != 1:
        connection.close()
        raise RuntimeError("최초 최고관리자 생성 잠금을 얻지 못했습니다.")

    try:
        with connection.begin():
            lock_admin_mutation(connection)
            existing = connection.execute(
                text("SELECT id FROM users WHERE role='super_admin' LIMIT 1 FOR UPDATE"),
            ).first()
            if existing:
                print("최고관리자 계정이 이미 있습니다. 기존 계정은 변경하지 않았습니다.")
                return
            for field, value in (("login_id", login_id), ("email", values["email"])):
                if connection.execute(
                    text(f"SELECT id FROM users WHERE {field}=:value"), {"value": value}
                ).first():
                    raise ValueError(f"이미 사용 중인 {field}입니다.")
            result = connection.execute(
                text(
                    "INSERT INTO users "
                    "(login_id,display_name,email,phone,password_hash,role,manager_id,registration_source) "
                    "VALUES (:login_id,:display_name,:email,:phone,:password_hash,'super_admin',NULL,'seed')"
                ),
                {**values, "login_id": login_id, "password_hash": password_digest},
            )
            created_id = result.lastrowid
    except IntegrityError as exc:
        raise ValueError("아이디 또는 이메일이 이미 사용 중입니다.") from exc
    finally:
        connection.execute(text("SELECT RELEASE_LOCK(:name)"), {"name": lock_name})
        connection.commit()
        connection.close()

    print(f"최초 최고관리자를 생성했습니다. 사용자 ID: {created_id}")


if __name__ == "__main__":
    main()
