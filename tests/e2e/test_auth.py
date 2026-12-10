"""Registration, login, token refresh and the current user's profile."""

import httpx

from tests.e2e.conftest import RegisteredUser, bearer
from tests.support import make_password, make_weak_password, unique_name


async def test_health(client: httpx.AsyncClient):
    r = await client.get("/api/health")
    assert r.status_code == 200


async def test_register_returns_tokens_and_user(client: httpx.AsyncClient):
    username = unique_name()
    r = await client.post(
        "/api/auth/register",
        json={
            "email": f"{username}@example.com",
            "username": username,
            "password": make_password(),
        },
    )
    assert r.status_code == 201
    body = r.json()
    assert {"access_token", "refresh_token", "token_type", "user"} <= body.keys()
    assert body["user"]["username"] == username
    assert "hashed_password" not in body["user"]


async def test_register_duplicate_email(
    client: httpx.AsyncClient, owner: RegisteredUser
):
    r = await client.post(
        "/api/auth/register",
        json={
            "email": owner.email,
            "username": unique_name(),
            "password": make_password(),
        },
    )
    assert r.status_code == 400
    assert r.json()["detail"] == "Email already registered"


async def test_register_weak_password(client: httpx.AsyncClient):
    username = unique_name()
    r = await client.post(
        "/api/auth/register",
        json={
            "email": f"{username}@example.com",
            "username": username,
            "password": make_weak_password(),
        },
    )
    assert r.status_code == 422


async def test_login_wrong_password(client: httpx.AsyncClient, owner: RegisteredUser):
    r = await client.post(
        "/api/auth/login", json={"login": owner.username, "password": make_password()}
    )
    assert r.status_code == 401
    assert r.headers["WWW-Authenticate"] == "Bearer"


async def test_login_by_username_and_by_email(
    client: httpx.AsyncClient, owner: RegisteredUser
):
    for login in (owner.username, owner.email):
        r = await client.post(
            "/api/auth/login", json={"login": login, "password": owner.password}
        )
        assert r.status_code == 200, login


async def test_refresh_returns_a_token_pair(
    client: httpx.AsyncClient, owner: RegisteredUser
):
    r = await client.post(
        "/api/auth/refresh", json={"refresh_token": owner.refresh_token}
    )
    assert r.status_code == 200
    assert {"access_token", "refresh_token"} <= r.json().keys()


async def test_refresh_rejects_an_access_token(
    client: httpx.AsyncClient, owner: RegisteredUser
):
    r = await client.post(
        "/api/auth/refresh", json={"refresh_token": owner.access_token}
    )
    assert r.status_code == 401
    assert r.json()["detail"] == "Invalid token type"


async def test_me(client: httpx.AsyncClient, owner: RegisteredUser):
    r = await client.get("/api/auth/me", headers=owner.headers)
    assert r.status_code == 200
    assert r.json()["username"] == owner.username


async def test_me_without_token_is_rejected(client: httpx.AsyncClient):
    r = await client.get("/api/auth/me")
    assert r.status_code in (401, 403)


async def test_update_profile(client: httpx.AsyncClient, owner: RegisteredUser):
    r = await client.put(
        "/api/auth/me", json={"full_name": "Form Owner"}, headers=owner.headers
    )
    assert r.status_code == 200
    assert r.json()["full_name"] == "Form Owner"
    assert r.json()["username"] == owner.username


async def test_change_password(client: httpx.AsyncClient, owner: RegisteredUser):
    new_password = make_password()
    r = await client.post(
        "/api/auth/change-password",
        json={"old_password": owner.password, "new_password": new_password},
        headers=owner.headers,
    )
    assert r.status_code == 200

    r = await client.post(
        "/api/auth/login", json={"login": owner.email, "password": new_password}
    )
    assert r.status_code == 200
    r = await client.post(
        "/api/auth/login", json={"login": owner.email, "password": owner.password}
    )
    assert r.status_code == 401


async def test_ai_requires_a_token(client: httpx.AsyncClient):
    r = await client.post("/api/ai/generate-form-from-text", json={"prompt": "x"})
    assert r.status_code in (401, 403)


async def test_expired_or_garbage_bearer_is_rejected(client: httpx.AsyncClient):
    r = await client.get("/api/auth/me", headers=bearer("not-a-jwt"))
    assert r.status_code == 401
