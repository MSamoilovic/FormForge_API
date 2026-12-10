"""Forms: create, read, partial update, delete, ownership and key scopes."""

import httpx

from tests.e2e.conftest import FORM, MakeAPIKey, RegisteredUser, SetRole


async def test_create_normalizes_legacy_field_types(form: dict):
    assert form["fields"][3]["type"] == "textArea"


async def test_create_with_trailing_slash(
    client: httpx.AsyncClient, owner: RegisteredUser
):
    r = await client.post("/api/forms/", json=FORM, headers=owner.headers)
    assert r.status_code == 201


async def test_create_without_fields(client: httpx.AsyncClient, owner: RegisteredUser):
    r = await client.post("/api/forms", json={"name": "x"}, headers=owner.headers)
    assert r.status_code == 422


async def test_create_requires_write_scope(
    client: httpx.AsyncClient, owner: RegisteredUser, make_api_key: MakeAPIKey
):
    read_only = await make_api_key(owner, "read")
    read_write = await make_api_key(owner, "read", "write")

    r = await client.post(
        "/api/forms", json=FORM, headers={"X-API-Key": read_only["key"]}
    )
    assert r.status_code == 403
    r = await client.post(
        "/api/forms", json=FORM, headers={"X-API-Key": read_write["key"]}
    )
    assert r.status_code == 201


async def test_forms_are_publicly_readable(client: httpx.AsyncClient, form: dict):
    r = await client.get(f"/api/forms/{form['id']}")
    assert r.status_code == 200
    assert r.json()["name"] == FORM["name"]


async def test_get_missing_form(client: httpx.AsyncClient):
    r = await client.get("/api/forms/999999")
    assert r.status_code == 404
    assert r.json()["detail"] == "Form not found"


async def test_list_requires_auth(client: httpx.AsyncClient):
    r = await client.get("/api/forms")
    assert r.status_code in (401, 403)


async def test_list_shows_only_own_forms(
    client: httpx.AsyncClient,
    owner: RegisteredUser,
    other: RegisteredUser,
    form: dict,
):
    r = await client.get("/api/forms", headers=owner.headers)
    assert r.status_code == 200
    assert [f["id"] for f in r.json()] == [form["id"]]

    r = await client.get("/api/forms", headers=other.headers)
    assert r.json() == []


async def test_partial_put_keeps_fields_that_were_not_sent(
    client: httpx.AsyncClient, owner: RegisteredUser, form: dict
):
    r = await client.put(
        f"/api/forms/{form['id']}",
        json={"name": "Renamed", "fields": FORM["fields"][:2]},
        headers=owner.headers,
    )
    assert r.status_code == 200
    updated = r.json()
    assert updated["name"] == "Renamed"
    assert len(updated["fields"]) == 2
    assert updated["description"] == FORM["description"]
    assert updated["submitMessage"] == FORM["submitMessage"]
    assert len(updated["rules"]) == 1
    assert updated["theme"]["primaryColor"] == "#123456"


async def test_another_user_cannot_modify_the_form(
    client: httpx.AsyncClient, other: RegisteredUser, form: dict
):
    r = await client.put(f"/api/forms/{form['id']}", json=FORM, headers=other.headers)
    assert r.status_code == 403
    assert r.json()["detail"] == "Not authorized to modify this form"

    r = await client.delete(f"/api/forms/{form['id']}", headers=other.headers)
    assert r.status_code == 403


async def test_delete_requires_delete_scope(
    client: httpx.AsyncClient,
    owner: RegisteredUser,
    make_api_key: MakeAPIKey,
    form: dict,
):
    key = await make_api_key(owner, "read", "write")
    r = await client.delete(
        f"/api/forms/{form['id']}", headers={"X-API-Key": key["key"]}
    )
    assert r.status_code == 403


async def test_update_missing_form(client: httpx.AsyncClient, owner: RegisteredUser):
    r = await client.put("/api/forms/999999", json=FORM, headers=owner.headers)
    assert r.status_code == 404


async def test_delete_form_with_submissions(
    client: httpx.AsyncClient, owner: RegisteredUser, form: dict
):
    r = await client.post(
        f"/api/submissions/{form['id']}/submissions", json={"data": {"q": "x"}}
    )
    assert r.status_code == 201

    r = await client.delete(f"/api/forms/{form['id']}", headers=owner.headers)
    assert r.status_code == 204
    assert (await client.get(f"/api/forms/{form['id']}")).status_code == 404


# --- Roles ---


async def test_viewer_cannot_create_forms(
    client: httpx.AsyncClient, owner: RegisteredUser, set_role: SetRole
):
    await set_role(owner, "viewer")
    r = await client.post("/api/forms", json=FORM, headers=owner.headers)
    assert r.status_code == 403
    assert "role" in r.json()["detail"]


async def test_viewer_cannot_create_forms_with_an_api_key(
    client: httpx.AsyncClient,
    owner: RegisteredUser,
    make_api_key: MakeAPIKey,
    set_role: SetRole,
):
    key = await make_api_key(owner, "write")
    await set_role(owner, "viewer")
    r = await client.post("/api/forms", json=FORM, headers={"X-API-Key": key["key"]})
    assert r.status_code == 403


async def test_viewer_cannot_modify_or_delete_its_own_forms(
    client: httpx.AsyncClient, owner: RegisteredUser, form: dict, set_role: SetRole
):
    await set_role(owner, "viewer")
    url = f"/api/forms/{form['id']}"

    r = await client.put(url, json=FORM | {"name": "Changed"}, headers=owner.headers)
    assert r.status_code == 403
    r = await client.delete(url, headers=owner.headers)
    assert r.status_code == 403

    r = await client.get(url)
    assert r.status_code == 200
    assert r.json()["name"] == FORM["name"]


async def test_viewer_can_still_read_its_forms_and_submissions(
    client: httpx.AsyncClient, owner: RegisteredUser, form: dict, set_role: SetRole
):
    await set_role(owner, "viewer")
    r = await client.get("/api/forms", headers=owner.headers)
    assert r.status_code == 200
    assert [f["id"] for f in r.json()] == [form["id"]]
    r = await client.get(f"/api/submissions/{form['id']}", headers=owner.headers)
    assert r.status_code == 200
