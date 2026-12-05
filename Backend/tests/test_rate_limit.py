"""Rate limiting and progressive account lockout on authentication routes."""
import rate_limit
from conftest import PASSWORD


def test_login_failures_are_limited_per_ip(client, accounts):
    for _ in range(5):
        response = client.post("/auth/login-json",
                               json={"email": "alice@example.org", "password": "incorrect"})
        assert response.status_code == 401

    blocked = client.post("/auth/login-json",
                          json={"email": "alice@example.org", "password": PASSWORD})
    assert blocked.status_code == 429
    assert int(blocked.headers["Retry-After"]) >= 1


def test_register_is_limited_per_ip(client):
    for index in range(5):
        response = client.post("/auth/register", json={
            "email": f"new{index}@example.org", "password": PASSWORD, "first_name": f"Nueva {index}",
        })
        assert response.status_code == 201, response.text

    blocked = client.post("/auth/register", json={
        "email": "blocked@example.org", "password": PASSWORD, "first_name": "Bloqueada",
    })
    assert blocked.status_code == 429


def test_change_password_is_limited_per_user(client, accounts):
    headers = accounts["alice"]["headers"]
    for _ in range(5):
        response = client.post("/auth/change-password", headers=headers,
                               json={"old_password": "incorrect", "new_password": "otra-clave-123"})
        assert response.status_code == 403

    blocked = client.post("/auth/change-password", headers=headers,
                          json={"old_password": PASSWORD, "new_password": "otra-clave-123"})
    assert blocked.status_code == 429


def test_repeated_failures_lock_the_account_even_with_the_right_password(client, accounts):
    for _ in range(10):
        rate_limit.record_account_failure("alice@example.org")

    blocked = client.post("/auth/login-json",
                          json={"email": "alice@example.org", "password": PASSWORD})
    assert blocked.status_code == 429
    assert int(blocked.headers["Retry-After"]) >= 300

    rate_limit.clear_account("alice@example.org")
    allowed = client.post("/auth/login-json",
                          json={"email": "alice@example.org", "password": PASSWORD})
    assert allowed.status_code == 200
