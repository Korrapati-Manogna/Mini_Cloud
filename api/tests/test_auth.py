"""Tests for signup, login, refresh tokens, and auth error handling."""

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Quota, User


def test_signup_hashes_password_and_creates_default_quota(
    client: TestClient, db_session: Session
) -> None:
    res = client.post(
        "/auth/signup",
        json={"email": "Alice@Example.com", "password": "strong-password-123"},
    )
    assert res.status_code == 201
    body = res.json()
    assert body["email"] == "alice@example.com"
    assert body["role"] == "user"
    assert "hashed_password" not in body

    user = db_session.scalar(select(User).where(User.email == "alice@example.com"))
    assert user is not None
    assert user.hashed_password != "strong-password-123"
    assert user.hashed_password.startswith("$argon2")

    quota = db_session.scalar(select(Quota).where(Quota.user_id == user.id))
    assert quota is not None
    assert quota.max_instances == 5


def test_signup_duplicate_email_returns_409(client: TestClient) -> None:
    payload = {"email": "bob@example.com", "password": "strong-password-123"}
    assert client.post("/auth/signup", json=payload).status_code == 201
    dup = client.post("/auth/signup", json=payload)
    assert dup.status_code == 409
    assert dup.json()["error_code"] == "HTTP_409"


def test_login_and_refresh_flow(client: TestClient) -> None:
    client.post(
        "/auth/signup",
        json={"email": "carol@example.com", "password": "strong-password-123"},
    )
    login_res = client.post(
        "/auth/login",
        json={"email": "carol@example.com", "password": "strong-password-123"},
    )
    assert login_res.status_code == 200
    tokens = login_res.json()
    assert tokens["token_type"] == "bearer"
    assert tokens["access_token"]
    assert tokens["refresh_token"]

    me_res = client.get("/auth/me", headers={"Authorization": f"Bearer {tokens['access_token']}"})
    assert me_res.status_code == 200
    assert me_res.json()["email"] == "carol@example.com"

    # Refresh token must not be accepted as an access token.
    bad_me = client.get("/auth/me", headers={"Authorization": f"Bearer {tokens['refresh_token']}"})
    assert bad_me.status_code == 401

    refresh_res = client.post(
        "/auth/refresh",
        json={"refresh_token": tokens["refresh_token"]},
    )
    assert refresh_res.status_code == 200
    assert refresh_res.json()["access_token"]


def test_login_wrong_password_returns_401(client: TestClient) -> None:
    client.post(
        "/auth/signup",
        json={"email": "dave@example.com", "password": "strong-password-123"},
    )
    res = client.post(
        "/auth/login",
        json={"email": "dave@example.com", "password": "wrong-password"},
    )
    assert res.status_code == 401
    assert res.json()["error_code"] == "HTTP_401"
