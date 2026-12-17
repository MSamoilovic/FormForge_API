"""Admin user management: a super_admin lists users, changes their roles and
(de)activates them. Changes apply to the user's existing tokens and keys."""

import httpx
import pytest

from tests.e2e.conftest import FORM, MakeAPIKey, RegisteredUser, SetRole

USERS = "/api/admin/users"


def user_url(user: RegisteredUser, action: str = "") -> str:
    return f"{USERS}/{user.id}{action}"


# --- Access ---


async def test_requires_a_jwt(
    client: httpx.AsyncClient, admin: RegisteredUser, make_api_key: MakeAPIKey
):
    r = await client.get(USERS)
    assert r.status_code == 401

    # JWT only: not even an admin's API key administers users.
    key = await make_api_key(admin, "read", "write", "delete")
    r = await client.get(USERS, headers={"X-API-Key": key["key"]})
    assert r.status_code == 401


@pytest.mark.parametrize("role", ["form_creator", "viewer", "org_admin"])
async def test_only_a_super_admin_may_manage_users(
    client: httpx.AsyncClient,
    owner: RegisteredUser,
    other: RegisteredUser,
    set_role: SetRole,
    role: str,
):
    await set_role(owner, role)
    for method, url, body in [
        ("GET", USERS, None),
        ("GET", user_url(other), None),
        ("PUT", user_url(other, "/role"), {"role": "viewer"}),
        ("POST", user_url(other, "/deactivate"), None),
        ("POST", user_url(other, "/activate"), None),
    ]:
        r = await client.request(method, url, json=body, headers=owner.headers)
        assert r.status_code == 403, (method, url)

    r = await client.get("/api/auth/me", headers=other.headers)
    assert r.json()["role"] == "form_creator"


# --- Reading ---


async def test_list_users(
    client: httpx.AsyncClient, admin: RegisteredUser, owner: RegisteredUser
):
    for url in (USERS, f"{USERS}/"):  # both, without a redirect (CORS)
        r = await client.get(url, headers=admin.headers)
        assert r.status_code == 200
        listed = r.json()
        ids = [u["id"] for u in listed]
        assert ids == sorted(ids)
        by_id = {u["id"]: u for u in listed}
        assert by_id[admin.id]["role"] == "super_admin"
        assert by_id[owner.id]["username"] == owner.username
        assert all("hashed_password" not in u for u in listed)


async def test_get_user(
    client: httpx.AsyncClient, admin: RegisteredUser, owner: RegisteredUser
):
    r = await client.get(user_url(owner), headers=admin.headers)
    assert r.status_code == 200
    assert r.json()["email"] == owner.email

    r = await client.get(f"{USERS}/999999999", headers=admin.headers)
    assert r.status_code == 404


# --- Roles ---


async def test_changed_role_applies_to_existing_tokens_and_keys(
    client: httpx.AsyncClient,
    admin: RegisteredUser,
    owner: RegisteredUser,
    make_api_key: MakeAPIKey,
):
    key = {"X-API-Key": (await make_api_key(owner, "write"))["key"]}

    r = await client.put(
        user_url(owner, "/role"), json={"role": "viewer"}, headers=admin.headers
    )
    assert r.status_code == 200
    assert r.json()["role"] == "viewer"
    for headers in (owner.headers, key):
        r = await client.post("/api/forms", json=FORM, headers=headers)
        assert r.status_code == 403

    r = await client.put(
        user_url(owner, "/role"), json={"role": "form_creator"}, headers=admin.headers
    )
    assert r.status_code == 200
    for headers in (owner.headers, key):
        r = await client.post("/api/forms", json=FORM, headers=headers)
        assert r.status_code == 201


async def test_promoted_user_can_manage_users(
    client: httpx.AsyncClient,
    admin: RegisteredUser,
    owner: RegisteredUser,
    other: RegisteredUser,
):
    r = await client.put(
        user_url(owner, "/role"), json={"role": "super_admin"}, headers=admin.headers
    )
    assert r.status_code == 200
    r = await client.get(user_url(other), headers=owner.headers)
    assert r.status_code == 200


@pytest.mark.parametrize(
    ("role", "status", "detail"),
    [
        ("org_admin", 400, "'org_admin'"),
        ("owner", 422, None),
    ],
    ids=["org-admin-not-yet", "unknown-role"],
)
async def test_rejected_roles(
    client: httpx.AsyncClient,
    admin: RegisteredUser,
    owner: RegisteredUser,
    role: str,
    status: int,
    detail: str | None,
):
    r = await client.put(
        user_url(owner, "/role"), json={"role": role}, headers=admin.headers
    )
    assert r.status_code == status
    if detail:
        assert detail in r.json()["detail"]


async def test_admin_cannot_change_own_role(
    client: httpx.AsyncClient, admin: RegisteredUser
):
    r = await client.put(
        user_url(admin, "/role"), json={"role": "viewer"}, headers=admin.headers
    )
    assert r.status_code == 400
    assert "your own role" in r.json()["detail"]


async def test_change_role_of_missing_user(
    client: httpx.AsyncClient, admin: RegisteredUser
):
    r = await client.put(
        f"{USERS}/999999999/role", json={"role": "viewer"}, headers=admin.headers
    )
    assert r.status_code == 404


# --- Deactivation ---


async def test_deactivated_user_is_locked_out_until_activated(
    client: httpx.AsyncClient,
    admin: RegisteredUser,
    owner: RegisteredUser,
    make_api_key: MakeAPIKey,
):
    key = {"X-API-Key": (await make_api_key(owner, "read"))["key"]}
    login = {"login": owner.username, "password": owner.password}

    r = await client.post(user_url(owner, "/deactivate"), headers=admin.headers)
    assert r.status_code == 200
    assert r.json()["is_active"] is False

    r = await client.get("/api/auth/me", headers=owner.headers)
    assert r.status_code == 400
    assert (await client.get("/api/forms", headers=key)).status_code == 401
    assert (await client.post("/api/auth/login", json=login)).status_code == 400
    r = await client.post(
        "/api/auth/refresh", json={"refresh_token": owner.refresh_token}
    )
    assert r.status_code == 401

    r = await client.post(user_url(owner, "/activate"), headers=admin.headers)
    assert r.status_code == 200
    assert r.json()["is_active"] is True

    assert (await client.get("/api/auth/me", headers=owner.headers)).status_code == 200
    assert (await client.get("/api/forms", headers=key)).status_code == 200
    assert (await client.post("/api/auth/login", json=login)).status_code == 200


async def test_admin_cannot_deactivate_themselves(
    client: httpx.AsyncClient, admin: RegisteredUser
):
    r = await client.post(user_url(admin, "/deactivate"), headers=admin.headers)
    assert r.status_code == 400
    assert "your own account" in r.json()["detail"]
    assert (await client.get(USERS, headers=admin.headers)).status_code == 200


@pytest.mark.parametrize("action", ["/deactivate", "/activate"])
async def test_status_change_of_missing_user(
    client: httpx.AsyncClient, admin: RegisteredUser, action: str
):
    r = await client.post(f"{USERS}/999999999{action}", headers=admin.headers)
    assert r.status_code == 404
