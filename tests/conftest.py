"""
Shared test setup.

The environment is set here, before anything from `app` is imported:
`Settings` and the database engine read it at import time. Everything else
(database credentials) still comes from `.env`.
"""

import os
import secrets
import uuid

# A throwaway database name per run. Only the e2e tests create it; unit tests
# never open a connection, so they run without PostgreSQL.
os.environ["DB_NAME"] = f"formforge_test_{uuid.uuid4().hex[:8]}"

# Tokens signed in tests never match a real deployment's key.
os.environ["SECRET_KEY"] = secrets.token_urlsafe(32)

# Tests never call the real AI provider (the AI tests use a fake service), so
# a placeholder key is enough and the suite runs without one in `.env` (CI).
os.environ.setdefault("GEMINI_API_KEY", "test-placeholder")


def pytest_addoption(parser):
    parser.addoption(
        "--update-openapi-baseline",
        action="store_true",
        help="overwrite tests/openapi_baseline.json with the current OpenAPI "
        "schema (only for an intended contract change)",
    )
