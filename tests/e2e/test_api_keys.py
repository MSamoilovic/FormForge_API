"""API keys: creation, listing, revocation and scope enforcement."""

import httpx

from tests.e2e.conftest import MakeAPIKey, RegisteredUser, SetRole


async def test_unknown_scope_is_rejected(
    client: httpx.AsyncClient, owner: RegisteredUser
):
    r = await client.post(
        "/api/auth/api-keys",
        json={"name": "bad", "scopes": ["admin"]},
        headers=owner.headers,
    )
    assert r.status_code == 422


async def test_create_returns_the_plaintext_key_once(
    client: httpx.AsyncClient, owner: RegisteredUser, make_api_key: MakeAPIKey
):
    created = await make_api_key(owner, "read", "write", "read")
    assert created["key"].startswith(created["key_prefix"])
    assert created["scopes"] == ["read", "write"]  # duplicates removed

    r = await client.get("/api/auth/api-keys", headers=owner.headers)
    assert r.status_code == 200
    listed = r.json()
    assert [k["id"] for k in listed] == [created["id"]]
    assert all("key_prefix" in k and "key" not in k for k in listed)


async def test_viewer_can_only_create_read_keys(
    client: httpx.AsyncClient,
    owner: RegisteredUser,
    make_api_key: MakeAPIKey,
    set_role: SetRole,
):
    await set_role(owner, "viewer")
    r = await client.post(
        "/api/auth/api-keys",
        json={"name": "ci", "scopes": ["read", "write", "delete"]},
        headers=owner.headers,
    )
    assert r.status_code == 403
    assert r.json()["detail"].endswith("scope: 'write', 'delete'")

    created = await make_api_key(owner, "read")
    assert created["scopes"] == ["read"]


async def test_revoked_key_is_rejected(
    client: httpx.AsyncClient, owner: RegisteredUser, make_api_key: MakeAPIKey
):
    key = await make_api_key(owner, "read")
    headers = {"X-API-Key": key["key"]}
    assert (await client.get("/api/forms", headers=headers)).status_code == 200

    r = await client.delete(f"/api/auth/api-keys/{key['id']}", headers=owner.headers)
    assert r.status_code == 200

    assert (await client.get("/api/forms", headers=headers)).status_code == 401


async def test_cannot_revoke_another_users_key(
    client: httpx.AsyncClient,
    owner: RegisteredUser,
    other: RegisteredUser,
    make_api_key: MakeAPIKey,
):
    key = await make_api_key(owner, "read")
    r = await client.delete(f"/api/auth/api-keys/{key['id']}", headers=other.headers)
    assert r.status_code == 403

    r = await client.delete("/api/auth/api-keys/999999", headers=owner.headers)
    assert r.status_code == 404


async def test_unknown_key_is_rejected(client: httpx.AsyncClient):
    r = await client.get("/api/forms", headers={"X-API-Key": "ff_not-a-real-key"})
    assert r.status_code == 401
