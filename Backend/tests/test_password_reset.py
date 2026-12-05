"""Administrator-issued recovery codes and session revocation."""
import datetime as dt

from sqlalchemy import select

import password_reset
from conftest import PASSWORD
from database.Base import SessionLocal
from models.PasswordReset import PasswordReset
from models.UserWeb import UserWeb

NEW_PASSWORD = "nueva-clave-123"


def issue_code(email: str) -> str:
    with SessionLocal() as db:
        user = db.scalar(select(UserWeb).where(UserWeb.email == email))
        code, _ = password_reset.issue(db, user)
        db.commit()
        return code


def reset(client, email: str, code: str, new_password: str = NEW_PASSWORD):
    return client.post("/auth/reset-password", json={
        "email": email, "code": code, "new_password": new_password,
    })


def test_admin_code_resets_password_and_revokes_old_tokens(client, accounts):
    old_headers = accounts["alice"]["headers"]
    code = issue_code("alice@example.org")

    response = reset(client, "alice@example.org", code)
    assert response.status_code == 200, response.text
    assert client.get("/auth/me", headers=old_headers).status_code == 401

    reused = reset(client, "alice@example.org", code, "otra-clave-456")
    assert reused.status_code == 400

    login = client.post("/auth/login-json", json={"email": "alice@example.org", "password": NEW_PASSWORD})
    assert login.status_code == 200


def test_expired_code_is_rejected(client, accounts):
    code = issue_code("alice@example.org")
    with SessionLocal() as db:
        user = db.scalar(select(UserWeb).where(UserWeb.email == "alice@example.org"))
        row = db.scalar(select(PasswordReset).where(PasswordReset.user_web_id == user.user_web_id))
        row.expires_at = dt.datetime.now(dt.timezone.utc) - dt.timedelta(seconds=1)
        db.commit()

    response = reset(client, "alice@example.org", code)
    assert response.status_code == 400


def test_new_code_invalidates_the_previous_one(client, accounts):
    first = issue_code("alice@example.org")
    second = issue_code("alice@example.org")

    assert reset(client, "alice@example.org", first).status_code == 400
    assert reset(client, "alice@example.org", second).status_code == 200


def test_reset_rejects_reusing_the_old_password(client, accounts):
    code = issue_code("alice@example.org")

    reused = reset(client, "alice@example.org", code, PASSWORD)
    assert reused.status_code == 422

    allowed = reset(client, "alice@example.org", code)
    assert allowed.status_code == 200


def test_unknown_email_gets_the_same_generic_error(client):
    response = reset(client, "nobody@example.org", "AAAAA-AAAAA")
    assert response.status_code == 400
    assert "código" in response.json()["detail"].lower()


def test_change_password_revokes_old_tokens_and_returns_a_new_one(client, accounts):
    headers = accounts["bob"]["headers"]
    response = client.post("/auth/change-password", headers=headers, json={
        "old_password": PASSWORD, "new_password": "otra-clave-789",
    })
    assert response.status_code == 200, response.text
    assert client.get("/auth/me", headers=headers).status_code == 401

    token = response.json()["access_token"]
    assert client.get("/auth/me", headers={"Authorization": f"Bearer {token}"}).status_code == 200
