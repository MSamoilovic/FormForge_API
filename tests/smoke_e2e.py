"""
End-to-end smoke test for the HTTP contract.

Safety net for the architecture refactor (docs/architecture-refactor.md):
run it after every phase. It only talks to the API over HTTP (in-process,
via httpx.ASGITransport), so it stays valid while the internals change.

What it does:
  1. creates a throwaway PostgreSQL database on the configured server
     (DB_HOST/DB_PORT/DB_USER/DB_PASSWORD from .env) and runs migrations;
  2. exercises auth, API keys, forms, submissions, CSV export and Excel import;
  3. compares the OpenAPI schema with a saved baseline;
  4. drops the database, even on failure.

Usage:
  uv run python tests/smoke_e2e.py                       # run + compare OpenAPI
  uv run python tests/smoke_e2e.py --write-openapi-baseline
  uv run python tests/smoke_e2e.py --openapi-baseline path/to/baseline.json

Exit code is 0 when every check passes, 1 otherwise. No AI provider calls
are made.
"""

import argparse
import asyncio
import csv
import difflib
import io
import json
import os
import subprocess
import sys
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_BASELINE = ROOT / "docs" / "openapi-baseline.json"
DB_NAME = f"formforge_smoke_{uuid.uuid4().hex[:8]}"

# Must be set before anything from `app` is imported: the engine and Settings
# read DB_NAME at import time.
os.environ["DB_NAME"] = DB_NAME
sys.path.insert(0, str(ROOT))

import asyncpg  # noqa: E402
import httpx  # noqa: E402

from app.core.config import settings  # noqa: E402


class Checker:
    def __init__(self) -> None:
        self.passed = 0
        self.failed: list[str] = []

    def check(self, name: str, condition: bool, detail: object = "") -> bool:
        if condition:
            self.passed += 1
            print(f"  ok    {name}")
        else:
            self.failed.append(name)
            print(f"  FAIL  {name}  {detail}")
        return condition

    def status(self, name: str, response: httpx.Response, expected: int) -> bool:
        return self.check(
            f"{name} -> {expected}",
            response.status_code == expected,
            f"got {response.status_code}: {response.text[:300]}",
        )


# --- Database lifecycle ---


async def _admin_connection() -> asyncpg.Connection:
    return await asyncpg.connect(
        user=settings.DB_USER,
        password=settings.DB_PASSWORD,
        host=settings.DB_HOST,
        port=settings.DB_PORT,
        database="postgres",
    )


async def create_database() -> None:
    conn = await _admin_connection()
    try:
        await conn.execute(f'CREATE DATABASE "{DB_NAME}"')
    finally:
        await conn.close()
    result = subprocess.run(
        ["uv", "run", "alembic", "upgrade", "head"],
        cwd=ROOT,
        env={**os.environ, "DB_NAME": DB_NAME},
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        raise RuntimeError(f"alembic upgrade failed:\n{result.stderr}")


async def drop_database() -> None:
    conn = await _admin_connection()
    try:
        await conn.execute(f'DROP DATABASE IF EXISTS "{DB_NAME}" WITH (FORCE)')
    finally:
        await conn.close()


# --- Scenarios ---

PASSWORD = "Passw0rd!"
NEW_PASSWORD = "N3wPassw0rd!"


async def register(client: httpx.AsyncClient, name: str) -> dict:
    r = await client.post(
        "/api/auth/register",
        json={"email": f"{name}@example.com", "username": name, "password": PASSWORD},
    )
    r.raise_for_status()
    return r.json()


def bearer(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


async def auth_scenarios(c: Checker, client: httpx.AsyncClient) -> dict:
    print("auth")
    r = await client.get("/api/health")
    c.status("health", r, 200)

    r = await client.post(
        "/api/auth/register",
        json={"email": "owner@example.com", "username": "owner", "password": PASSWORD},
    )
    c.status("register", r, 201)
    body = r.json()
    c.check(
        "register returns tokens and user",
        {"access_token", "refresh_token", "token_type", "user"} <= body.keys()
        and body["user"]["username"] == "owner",
        body,
    )

    r = await client.post(
        "/api/auth/register",
        json={"email": "owner@example.com", "username": "other", "password": PASSWORD},
    )
    c.status("register duplicate email", r, 400)

    r = await client.post(
        "/api/auth/register",
        json={"email": "weak@example.com", "username": "weak", "password": "weakpass"},
    )
    c.status("register weak password", r, 422)

    r = await client.post(
        "/api/auth/login", json={"login": "owner", "password": "Wrong0ne!"}
    )
    c.status("login wrong password", r, 401)

    r = await client.post(
        "/api/auth/login", json={"login": "owner", "password": PASSWORD}
    )
    c.status("login by username", r, 200)
    tokens = r.json()

    r = await client.post(
        "/api/auth/refresh", json={"refresh_token": tokens["refresh_token"]}
    )
    c.status("refresh", r, 200)
    c.check(
        "refresh returns a token pair",
        {"access_token", "refresh_token"} <= r.json().keys(),
    )

    r = await client.post(
        "/api/auth/refresh", json={"refresh_token": tokens["access_token"]}
    )
    c.status("refresh with an access token", r, 401)

    access = tokens["access_token"]
    r = await client.get("/api/auth/me", headers=bearer(access))
    c.status("GET /me", r, 200)

    r = await client.get("/api/auth/me")
    c.check(
        "GET /me without token is rejected", r.status_code in (401, 403), r.status_code
    )

    r = await client.put(
        "/api/auth/me", json={"full_name": "Form Owner"}, headers=bearer(access)
    )
    c.status("PUT /me", r, 200)
    c.check(
        "PUT /me updates full_name", r.json().get("full_name") == "Form Owner", r.json()
    )

    r = await client.post(
        "/api/auth/change-password",
        json={"old_password": PASSWORD, "new_password": NEW_PASSWORD},
        headers=bearer(access),
    )
    c.status("change password", r, 200)

    r = await client.post(
        "/api/auth/login", json={"login": "owner@example.com", "password": NEW_PASSWORD}
    )
    c.status("login by email with new password", r, 200)
    owner_token = r.json()["access_token"]

    r = await client.post("/api/ai/generate-form-from-text", json={"prompt": "x"})
    c.check("AI without token is rejected", r.status_code in (401, 403), r.status_code)

    return {"owner": owner_token}


async def api_key_scenarios(c: Checker, client: httpx.AsyncClient, owner: str) -> dict:
    print("api keys")
    h = bearer(owner)

    r = await client.post(
        "/api/auth/api-keys", json={"name": "bad", "scopes": ["admin"]}, headers=h
    )
    c.status("create key with unknown scope", r, 422)

    r = await client.post(
        "/api/auth/api-keys",
        json={"name": "rw", "scopes": ["read", "write", "read"]},
        headers=h,
    )
    c.status("create read/write key", r, 201)
    created = r.json()
    c.check(
        "create response has plaintext key and prefix",
        created.get("key", "").startswith(created.get("key_prefix", "?")),
        created,
    )
    c.check(
        "scopes are deduplicated", created.get("scopes") == ["read", "write"], created
    )

    r = await client.post(
        "/api/auth/api-keys", json={"name": "ro", "scopes": ["read"]}, headers=h
    )
    read_only = r.json()["key"]

    r = await client.post(
        "/api/auth/api-keys", json={"name": "revoke-me", "scopes": ["read"]}, headers=h
    )
    revoke_me = r.json()

    r = await client.get("/api/auth/api-keys", headers=h)
    c.status("list keys", r, 200)
    listed = r.json()
    c.check(
        "list shows prefixes, never the key",
        len(listed) == 3 and all("key_prefix" in k and "key" not in k for k in listed),
        listed,
    )

    r = await client.delete(f"/api/auth/api-keys/{revoke_me['id']}", headers=h)
    c.status("revoke key", r, 200)
    r = await client.get("/api/forms", headers={"X-API-Key": revoke_me["key"]})
    c.status("revoked key is rejected", r, 401)

    return {"rw": created["key"], "ro": read_only}


FORM = {
    "name": "Smoke form",
    "description": "Created by the smoke test",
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


async def form_scenarios(
    c: Checker, client: httpx.AsyncClient, owner: str, other: str, keys: dict
) -> int:
    print("forms")
    r = await client.get("/api/forms")
    c.check(
        "list forms without auth is rejected",
        r.status_code in (401, 403),
        r.status_code,
    )

    r = await client.post("/api/forms", json=FORM, headers=bearer(owner))
    c.status("create form", r, 201)
    form = r.json()
    form_id = form["id"]
    c.check(
        "legacy field type is normalized",
        form["fields"][3]["type"] == "textArea",
        form["fields"][3],
    )

    r = await client.post("/api/forms/", json=FORM, headers=bearer(owner))
    c.status("create form (trailing slash)", r, 201)

    r = await client.post("/api/forms", json={"name": "x"}, headers=bearer(owner))
    c.status("create form without fields", r, 422)

    r = await client.post("/api/forms", json=FORM, headers={"X-API-Key": keys["ro"]})
    c.status("create form with read-only key", r, 403)

    r = await client.post("/api/forms", json=FORM, headers={"X-API-Key": keys["rw"]})
    c.status("create form with write key", r, 201)

    r = await client.get(f"/api/forms/{form_id}")
    c.status("get form publicly", r, 200)

    r = await client.get("/api/forms/999999")
    c.status("get missing form", r, 404)

    r = await client.get("/api/forms", headers=bearer(owner))
    c.status("list own forms", r, 200)
    c.check("list has the owner's 3 forms", len(r.json()) == 3, len(r.json()))

    r = await client.get("/api/forms", headers=bearer(other))
    c.check("another user sees none of them", r.json() == [], r.json())

    # Partial PUT: only name and fields are sent; the rest must survive.
    r = await client.put(
        f"/api/forms/{form_id}",
        json={"name": "Renamed", "fields": FORM["fields"][:2]},
        headers=bearer(owner),
    )
    c.status("partial PUT", r, 200)
    updated = r.json()
    c.check(
        "partial PUT keeps fields that weren't sent",
        updated["name"] == "Renamed"
        and len(updated["fields"]) == 2
        and updated["description"] == FORM["description"]
        and updated["submitMessage"] == FORM["submitMessage"]
        and len(updated["rules"]) == 1
        and updated["theme"]["primaryColor"] == "#123456",
        updated,
    )

    r = await client.put(f"/api/forms/{form_id}", json=FORM, headers=bearer(other))
    c.status("another user updates the form", r, 403)

    r = await client.delete(f"/api/forms/{form_id}", headers=bearer(other))
    c.status("another user deletes the form", r, 403)

    r = await client.delete(f"/api/forms/{form_id}", headers={"X-API-Key": keys["rw"]})
    c.status("delete with a key lacking 'delete' scope", r, 403)

    r = await client.put("/api/forms/999999", json=FORM, headers=bearer(owner))
    c.status("update missing form", r, 404)

    return form_id


SUBMISSIONS = [
    {"q": '=HYPERLINK("http://x","c")', "n": -5},
    {"q": "  +1+2", "n": 1},
    {"q": "@SUM(A1)", "n": 2},
    {"q": "50% off", "n": 3},
    {"q": "a_b", "n": 4},
    {"q": "axb", "n": 5},
    {"q": "plain", "n": 6, "=evil()": "y"},
]


async def submission_scenarios(
    c: Checker,
    client: httpx.AsyncClient,
    owner: str,
    other: str,
    keys: dict,
    form_id: int,
) -> None:
    print("submissions")
    base = f"/api/submissions/{form_id}"
    for data in SUBMISSIONS:
        r = await client.post(f"{base}/submissions", json={"data": data})
        if r.status_code != 201:
            c.status("submit", r, 201)
            break
    else:
        c.check("submit (public, no auth)", True)

    r = await client.post("/api/submissions/999999/submissions", json={"data": {}})
    c.status("submit to missing form", r, 404)

    r = await client.post(
        f"{base}/submissions",
        json={"data": {"q": "x" * (settings.SUBMISSION_MAX_BYTES + 1)}},
    )
    c.status("oversized submission", r, 413)

    r = await client.get(base, headers=bearer(owner))
    c.status("list submissions", r, 200)
    c.check("all submissions listed", len(r.json()) == len(SUBMISSIONS), len(r.json()))

    r = await client.get(base, headers={"X-API-Key": keys["ro"]})
    c.status("list submissions with read key", r, 200)

    r = await client.get(base)
    c.check("list without auth is rejected", r.status_code in (401, 403), r.status_code)

    r = await client.get(base, headers=bearer(other))
    c.status("another user lists submissions", r, 403)

    r = await client.get(f"{base}/export", headers=bearer(owner))
    c.status("CSV export", r, 200)
    rows = list(csv.reader(io.StringIO(r.text)))
    header, values = rows[0], [row[2] for row in rows[1:]]
    c.check("CSV header sanitized", "'=evil()" in header, header)
    c.check(
        "CSV formulas neutralized",
        {'\'=HYPERLINK("http://x","c")', "'  +1+2", "'@SUM(A1)"} <= set(values),
        values,
    )
    c.check("CSV numbers untouched", "-5" in [row[3] for row in rows[1:]], rows)

    r = await client.get(f"{base}/export", params={"q": "%"}, headers=bearer(owner))
    got = [row[2] for row in list(csv.reader(io.StringIO(r.text)))[1:]]
    c.check("export filter '%' is literal", got == ["50% off"], got)

    r = await client.get(f"{base}/export", params={"q": "_"}, headers=bearer(owner))
    got = [row[2] for row in list(csv.reader(io.StringIO(r.text)))[1:]]
    c.check("export filter '_' is literal", got == ["a_b"], got)

    r = await client.get(
        f"{base}/export", params={"q": "no-such-value"}, headers=bearer(owner)
    )
    c.status("export with no matches", r, 404)


async def excel_scenarios(c: Checker, client: httpx.AsyncClient, owner: str) -> None:
    print("excel import")
    r = await client.get("/api/forms/import/template")
    c.status("download template", r, 200)
    template = r.content

    xlsx = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    r = await client.post(
        "/api/forms/import/excel/preview",
        files={"file": ("template.xlsx", template, xlsx)},
    )
    c.status("preview import of the template", r, 200)
    body = r.json()
    c.check(
        "preview returns a form with fields",
        body.get("success") is True and len(body.get("form", {}).get("fields", [])) > 0,
        body,
    )

    r = await client.post(
        "/api/forms/import/excel",
        files={"file": ("template.xlsx", template, xlsx)},
        headers=bearer(owner),
    )
    c.status("authenticated import of the template", r, 200)

    r = await client.post(
        "/api/forms/import/excel/preview",
        files={"file": ("form.txt", b"not excel", "text/plain")},
    )
    c.status("preview with wrong extension", r, 400)

    r = await client.post(
        "/api/forms/import/excel/preview",
        files={"file": ("broken.xlsx", b"not a zip", xlsx)},
    )
    c.status("preview with a corrupt file", r, 400)


async def delete_scenarios(
    c: Checker, client: httpx.AsyncClient, owner: str, form_id: int
) -> None:
    print("delete")
    r = await client.delete(f"/api/forms/{form_id}", headers=bearer(owner))
    c.status("delete form that has submissions", r, 204)
    r = await client.get(f"/api/forms/{form_id}")
    c.status("deleted form is gone", r, 404)


# --- OpenAPI ---


def openapi_json() -> str:
    from app.main import app

    return json.dumps(app.openapi(), indent=1, sort_keys=True) + "\n"


def compare_openapi(c: Checker, baseline: Path) -> None:
    print("openapi")
    current = openapi_json()
    if not baseline.exists():
        c.check(
            f"OpenAPI baseline exists ({baseline})",
            False,
            "run with --write-openapi-baseline",
        )
        return
    expected = baseline.read_text()
    same = current == expected
    detail = ""
    if not same:
        diff = difflib.unified_diff(
            expected.splitlines(),
            current.splitlines(),
            "baseline",
            "current",
            lineterm="",
        )
        detail = "\n" + "\n".join(list(diff)[:80])
    c.check("OpenAPI matches the baseline", same, detail)


# --- Main ---


async def run(args: argparse.Namespace) -> int:
    c = Checker()
    if args.write_openapi_baseline:
        args.openapi_baseline.write_text(openapi_json())
        print(f"wrote OpenAPI baseline to {args.openapi_baseline}")

    print(f"database {DB_NAME}")
    await create_database()
    try:
        from app.infrastructure.database.session import engine
        from app.main import app

        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(
            transport=transport, base_url="http://smoke"
        ) as client:
            tokens = await auth_scenarios(c, client)
            other = (await register(client, "intruder"))["access_token"]
            keys = await api_key_scenarios(c, client, tokens["owner"])
            form_id = await form_scenarios(c, client, tokens["owner"], other, keys)
            await submission_scenarios(c, client, tokens["owner"], other, keys, form_id)
            await excel_scenarios(c, client, tokens["owner"])
            await delete_scenarios(c, client, tokens["owner"], form_id)
        await engine.dispose()
    finally:
        await drop_database()

    if not args.skip_openapi:
        compare_openapi(c, args.openapi_baseline)

    print(f"\n{c.passed} passed, {len(c.failed)} failed")
    for name in c.failed:
        print(f"  - {name}")
    return 1 if c.failed else 0


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--openapi-baseline", type=Path, default=DEFAULT_BASELINE)
    parser.add_argument(
        "--write-openapi-baseline",
        action="store_true",
        help="save the current OpenAPI schema as the baseline before running",
    )
    parser.add_argument("--skip-openapi", action="store_true")
    sys.exit(asyncio.run(run(parser.parse_args())))


if __name__ == "__main__":
    main()
