"""
Fixtures for end-to-end tests over HTTP.

The tests talk to the app only through HTTP (in-process, httpx.ASGITransport),
so they stay valid while the internals change. Once per run, a throwaway
PostgreSQL database is created on the configured server (DB_HOST/DB_PORT/
DB_USER/DB_PASSWORD from .env), migrated with Alembic, and dropped at the
end, also on failure. Each test registers its own users, so tests don't
depend on each other's data.
"""

import subprocess
import sys
from collections.abc import AsyncIterator, Awaitable, Callable
from dataclasses import dataclass
from pathlib import Path

import asyncpg
import httpx
import pytest

from app.core.config import settings
from tests.support import make_password, unique_name

ROOT = Path(__file__).resolve().parents[2]


def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    # Every test in this directory needs the database: mark them all, so
    # `pytest -m "not e2e"` runs the unit tests alone.
    for item in items:
        if Path(item.fspath).is_relative_to(Path(__file__).parent):
            item.add_marker(pytest.mark.e2e)


# --- Database ---


async def _admin_connection(database: str = "postgres") -> asyncpg.Connection:
    return await asyncpg.connect(
        user=settings.DB_USER,
        password=settings.DB_PASSWORD,
        host=settings.DB_HOST,
        port=settings.DB_PORT,
        database=database,
    )


@pytest.fixture(scope="session")
async def database() -> AsyncIterator[str]:
    name = settings.DB_NAME
    conn = await _admin_connection()
    try:
        await conn.execute(f'CREATE DATABASE "{name}"')
    finally:
        await conn.close()
    try:
        result = subprocess.run(
            [sys.executable, "-m", "alembic", "upgrade", "head"],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=False,
        )
        if result.returncode != 0:
            pytest.fail(f"alembic upgrade failed:\n{result.stderr}", pytrace=False)
        yield name
    finally:
        from app.infrastructure.database.session import engine

        await engine.dispose()
        conn = await _admin_connection()
        try:
            await conn.execute(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')
        finally:
            await conn.close()


@pytest.fixture(scope="session")
async def client(database: str) -> AsyncIterator[httpx.AsyncClient]:
    from app.main import app

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
        yield c


# --- Users and keys ---


def bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


@dataclass
class RegisteredUser:
    id: int
    username: str
    email: str
    password: str
    access_token: str
    refresh_token: str

    @property
    def headers(self) -> dict[str, str]:
        return bearer(self.access_token)


MakeUser = Callable[[], Awaitable[RegisteredUser]]


@pytest.fixture
def make_user(client: httpx.AsyncClient) -> MakeUser:
    async def make() -> RegisteredUser:
        username, password = unique_name(), make_password()
        email = f"{username}@example.com"
        r = await client.post(
            "/api/auth/register",
            json={"email": email, "username": username, "password": password},
        )
        assert r.status_code == 201, r.text
        body = r.json()
        return RegisteredUser(
            id=body["user"]["id"],
            username=username,
            email=email,
            password=password,
            access_token=body["access_token"],
            refresh_token=body["refresh_token"],
        )

    return make


@pytest.fixture
async def owner(make_user: MakeUser) -> RegisteredUser:
    return await make_user()


@pytest.fixture
async def other(make_user: MakeUser) -> RegisteredUser:
    """A second user, for checking that one user can't touch another's data."""
    return await make_user()


@pytest.fixture
async def admin(make_user: MakeUser) -> RegisteredUser:
    """A super_admin, made the way the first admin is bootstrapped (the
    `make-admin` command): registration only creates form creators."""
    from app.database.make_admin import make_admin

    user = await make_user()
    assert await make_admin(user.username) is not None
    return user


SetRole = Callable[[RegisteredUser, str], Awaitable[None]]


@pytest.fixture
def set_role(database: str) -> SetRole:
    """Change a user's role in the database: shorter than going through the
    admin API in tests that aren't about it. The user's existing tokens keep
    working: the role is read per request."""

    async def set_(user: RegisteredUser, role: str) -> None:
        conn = await _admin_connection(database)
        try:
            await conn.execute(
                "UPDATE users SET role = $1 WHERE username = $2", role, user.username
            )
        finally:
            await conn.close()

    return set_


MakeAPIKey = Callable[..., Awaitable[dict]]


@pytest.fixture
def make_api_key(client: httpx.AsyncClient) -> MakeAPIKey:
    """Create an API key; returns the create response (with the plaintext key)."""

    async def make(user: RegisteredUser, *scopes: str) -> dict:
        r = await client.post(
            "/api/auth/api-keys",
            json={"name": unique_name("key"), "scopes": list(scopes)},
            headers=user.headers,
        )
        assert r.status_code == 201, r.text
        return r.json()

    return make


# --- Forms ---

FORM = {
    "name": "Test form",
    "description": "Created by the e2e tests",
    "submitMessage": "Thanks!",
    "fields": [
        {"id": "q", "type": "text", "label": "Question", "required": True},
        {"id": "n", "type": "number", "label": "Number", "min": 0, "max": 10},
        {
            "id": "color",
            "type": "select",
            "label": "Color",
            "options": [{"label": "Red", "value": "red"}],
        },
        {"id": "notes", "type": "TEXT_AREA", "label": "Notes"},
    ],
    "rules": [
        {
            "id": "r1",
            "conditions": [{"fieldId": "n", "operator": "greaterThan", "value": 5}],
            "actions": [{"targetFieldId": "notes", "type": "show"}],
        }
    ],
    "theme": {"primaryColor": "#123456"},
}


@pytest.fixture
async def form(client: httpx.AsyncClient, owner: RegisteredUser) -> dict:
    """A form owned by `owner`, as returned by the create endpoint."""
    r = await client.post("/api/forms", json=FORM, headers=owner.headers)
    assert r.status_code == 201, r.text
    return r.json()
