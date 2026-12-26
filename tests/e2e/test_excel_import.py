"""Excel import: template download and parsing an upload into a form."""

import httpx
import pytest

from app.core.config import settings
from tests.e2e.conftest import RegisteredUser, SetRole

XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


@pytest.fixture
async def template(client: httpx.AsyncClient) -> bytes:
    r = await client.get("/api/forms/import/template")
    assert r.status_code == 200
    return r.content


async def test_preview_of_the_template(client: httpx.AsyncClient, template: bytes):
    r = await client.post(
        "/api/forms/import/excel/preview",
        files={"file": ("template.xlsx", template, XLSX)},
    )
    assert r.status_code == 200
    body = r.json()
    assert body["success"] is True
    assert len(body["form"]["fields"]) > 0


async def test_authenticated_import_of_the_template(
    client: httpx.AsyncClient, owner: RegisteredUser, template: bytes
):
    r = await client.post(
        "/api/forms/import/excel",
        files={"file": ("template.xlsx", template, XLSX)},
        headers=owner.headers,
    )
    assert r.status_code == 200


async def test_viewer_cannot_import(
    client: httpx.AsyncClient,
    owner: RegisteredUser,
    template: bytes,
    set_role: SetRole,
):
    await set_role(owner, "viewer")
    r = await client.post(
        "/api/forms/import/excel",
        files={"file": ("template.xlsx", template, XLSX)},
        headers=owner.headers,
    )
    assert r.status_code == 403
    assert "role" in r.json()["detail"]


async def test_import_requires_auth(client: httpx.AsyncClient, template: bytes):
    r = await client.post(
        "/api/forms/import/excel",
        files={"file": ("template.xlsx", template, XLSX)},
    )
    assert r.status_code in (401, 403)


@pytest.mark.parametrize(
    ("filename", "content", "media_type"),
    [
        ("form.txt", b"not excel", "text/plain"),
        ("broken.xlsx", b"not a zip", XLSX),
    ],
    ids=["wrong-extension", "corrupt-file"],
)
async def test_preview_rejects_bad_files(
    client: httpx.AsyncClient, filename: str, content: bytes, media_type: str
):
    r = await client.post(
        "/api/forms/import/excel/preview",
        files={"file": (filename, content, media_type)},
    )
    assert r.status_code == 400


async def test_oversized_upload_is_refused(client: httpx.AsyncClient):
    r = await client.post(
        "/api/forms/import/excel/preview",
        files={
            "file": ("big.xlsx", b"x" * (settings.EXCEL_IMPORT_MAX_BYTES + 1), XLSX)
        },
    )
    assert r.status_code == 413
