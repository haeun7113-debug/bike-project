import json

import pytest
from fastapi import FastAPI, HTTPException
from pydantic import ValidationError
from fastapi.testclient import TestClient

from app.auth import ChangePassword, Login, Profile, Register, confirm, digest, normalize_login_id, profile_values
from app.database import settings
from app.main import app, internal_error


@pytest.fixture
def public_client(monkeypatch):
    monkeypatch.setattr(settings, "data_source", "csv")
    monkeypatch.setattr(settings, "db_url", "")
    return TestClient(app)


def test_profile_values_trim_name_normalize_email_and_phone():
    profile = Profile(
        display_name="  자전거 이용자  ",
        email="Member@Example.com",
        phone=" 010-1234 5678 ",
    )

    assert profile_values(profile) == {
        "display_name": "자전거 이용자",
        "email": "member@example.com",
        "phone": "01012345678",
    }


@pytest.mark.parametrize("phone", ["123456789", "010-1234-56789", "+821012345678"])
def test_profile_values_reject_invalid_phone(phone):
    profile = Profile(display_name="이용자", email="member@example.com", phone=phone)

    with pytest.raises(HTTPException) as error:
        profile_values(profile)

    assert error.value.status_code == 400
    assert error.value.detail["field"] == "phone"


def test_registration_trims_login_id_and_keeps_password_whitespace():
    registration = Register(
        login_id="  rider_01  ",
        display_name=" 이용자 ",
        email="member@example.com",
        password=" 12345678901",
        password_confirm=" 12345678901",
    )

    assert normalize_login_id(registration.login_id) == "rider_01"
    assert registration.password == " 12345678901"
    confirm(registration.password, registration.password_confirm)


@pytest.mark.parametrize("length", [11, 129])
def test_new_password_rejects_out_of_range_lengths(length):
    password = "x" * length
    with pytest.raises(ValidationError):
        Register(login_id="rider_01", display_name="이용자", email="member@example.com",
                 password=password, password_confirm=password)
    with pytest.raises(ValidationError):
        ChangePassword(current_password="x", new_password=password, password_confirm=password)


@pytest.mark.parametrize("length", [12, 128])
def test_new_password_accepts_boundary_lengths_without_composition_rules(length):
    password = "바" * length
    assert Register(login_id="rider_01", display_name="이용자", email="member@example.com",
                    password=password, password_confirm=password).password == password
    assert ChangePassword(current_password="x", new_password=password, password_confirm=password).new_password == password


@pytest.mark.parametrize("length", [1, 129])
def test_legacy_login_and_current_password_remain_valid(length):
    legacy = "x" * length
    assert Login(login_id="rider_01", password=legacy).password == legacy
    assert ChangePassword(current_password=legacy, new_password="y" * 12,
                          password_confirm="y" * 12).current_password == legacy


def test_password_fields_reject_empty_values():
    with pytest.raises(ValidationError):
        ChangePassword(
            current_password="current password",
            new_password="",
            password_confirm="",
        )


def test_password_confirmation_reports_the_confirmation_field():
    with pytest.raises(HTTPException) as error:
        confirm("first password", "different password")

    assert error.value.status_code == 400
    assert error.value.detail["field"] == "password_confirm"


def test_session_token_digest_is_stable_and_sha256_sized():
    token = "one-time-session-token"

    assert digest(token) == digest(token)
    assert len(digest(token)) == 64


def test_internal_error_response_hides_exception_details():
    test_app = FastAPI()
    test_app.add_exception_handler(Exception, internal_error)

    @test_app.get("/internal-error")
    def raise_internal_error():
        raise RuntimeError("database credentials")

    response = TestClient(test_app, raise_server_exceptions=False).get("/internal-error")

    assert response.status_code == 500
    assert response.json() == {
        "code": "INTERNAL_ERROR",
        "message": "서버 내부 오류가 발생했습니다",
    }


def test_analysis_periods_are_available_without_a_session(public_client):
    response = public_client.get("/api/periods")

    assert response.status_code == 200
    assert response.json()["periods"]


def test_analysis_is_available_without_a_session(public_client):
    response = public_client.get("/api/analysis")

    assert response.status_code == 200
    assert response.json()["stations"]


def test_station_detail_is_available_without_a_session(public_client):
    response = public_client.get("/api/stations/00102")

    assert response.status_code == 200
    assert response.json()["station"]["station_id"] == "00102"
