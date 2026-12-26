"""Login and registration: per-IP rate limit and password length limits."""

from collections.abc import Iterator

import httpx
import pytest

from app.api.v1.auth import login_limiter, register_limiter
from tests.e2e.conftest import RegisteredUser
from tests.support import make_password, unique_name


@pytest.fixture
def low_limits(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    for limiter in (login_limiter, register_limiter):
        limiter.reset()
        monkeypatch.setattr(limiter, "limit", 2)
    yield
    for limiter in (login_limiter, register_limiter):
        limiter.reset()


def _registration() -> dict:
    name = unique_name()
    return {
        "email": f"{name}@example.com",
        "username": name,
        "password": make_password(),
    }


async def test_login_is_rate_limited_per_ip(
    client: httpx.AsyncClient, owner: RegisteredUser, low_limits: None
):
    wrong = {"login": owner.username, "password": make_password()}
    for _ in range(2):
        assert (await client.post("/api/auth/login", json=wrong)).status_code == 401

    # The right password doesn't help once the budget is used up.
    right = {"login": owner.username, "password": owner.password}
    r = await client.post("/api/auth/login", json=right)
    assert r.status_code == 429
    assert int(r.headers["Retry-After"]) >= 1

    # Registration has a budget of its own.
    r = await client.post("/api/auth/register", json=_registration())
    assert r.status_code == 201


async def test_registration_is_rate_limited_per_ip(
    client: httpx.AsyncClient, low_limits: None
):
    for _ in range(2):
        r = await client.post("/api/auth/register", json=_registration())
        assert r.status_code == 201
    r = await client.post("/api/auth/register", json=_registration())
    assert r.status_code == 429


async def test_password_over_72_bytes_is_refused_at_registration(
    client: httpx.AsyncClient,
):
    # 73 bytes: ASCII, so as many characters; bcrypt would ignore the rest.
    body = _registration() | {"password": "Aa1" + "x" * 70}
    r = await client.post("/api/auth/register", json=body)
    assert r.status_code == 422
    assert "72 bytes" in r.text


async def test_long_password_at_login_is_a_401_not_a_500(
    client: httpx.AsyncClient, owner: RegisteredUser
):
    r = await client.post(
        "/api/auth/login", json={"login": owner.username, "password": "A" * 100}
    )
    assert r.status_code == 401
