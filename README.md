# FormForge API

FormForge API is the backend service powering **FormForge**, a dynamic form builder with a rule engine and AI-assisted form generation. It manages form schemas, handles user submissions, and exposes data for export and integrations.

Built with **FastAPI** and following **Clean Architecture**, the codebase keeps a clear separation between API, business logic, domain models, and infrastructure.

---

## Features

- **Dynamic forms** — field definitions, validations, and conditional rules stored as JSON and evaluated in the service layer
- **Submissions** — collect, query (with per-field filtering), and export submissions to CSV
- **AI form generation** — turn a plain-text description into a form schema via an OpenAI-compatible provider (Gemini by default)
- **Excel import** — download a template, then upload a filled `.xlsx` to generate a form
- **Authentication** — JWT (access + refresh) and API keys for machine-to-machine access, with role-based access control
- **User administration** — a `super_admin` lists users, changes their roles, and deactivates or reactivates accounts

## Technology Stack

| Concern | Choice |
|---|---|
| Framework | FastAPI |
| Language | Python 3.12+ |
| Database | PostgreSQL 16 |
| ORM | SQLAlchemy 2.0 (async) |
| Migrations | Alembic |
| Validation | Pydantic v2 |
| Package manager | [uv](https://docs.astral.sh/uv/) |
| AI | OpenAI-compatible API (Gemini by default) |

## Architecture

```
app/api/            → Routes (FastAPI routers), Pydantic schemas, error → HTTP mapping
app/application/    → Commands, queries and their handlers per module (forms, submissions, auth, users) + repository interfaces
app/domain/         → SQLAlchemy ORM entities + form definition value objects
app/infrastructure/ → Repository implementations + DB session
```

Dependency flow: `api → application → domain ← infrastructure`. Dependencies are wired in [app/api/deps.py](app/api/deps.py) and injected into route handlers via FastAPI's `Depends()`.

---

## Prerequisites

- Python **3.12+**
- [uv](https://docs.astral.sh/uv/getting-started/installation/)
- PostgreSQL for local development (expected on `localhost:5433`)
- Docker (optional, for running the full stack)

## Getting Started

### 1. Clone and configure

```bash
git clone <your-repository-url>
cd FormForge_API
cp env.template .env
```

Open `.env` and set the database credentials and a `SECRET_KEY`. AI settings are optional: set `AI_API_KEY` for Gemini, or point `AI_BASE_URL`/`AI_MODEL` at a local Ollama (see `env.template`). The secret key is **required** — generate one with:

```bash
python -c "import secrets; print(secrets.token_urlsafe(32))"
```

### 2. Run locally with uv (development)

Uses your local PostgreSQL on port `5433`. Create the database once, e.g.:

```bash
createdb -h localhost -p 5433 -U <user> formforge_db
```

Then:

```bash
uv sync                    # install dependencies
uv run alembic upgrade head   # apply migrations
uv run dev                 # start the dev server (hot reload)
```

### 3. Run the full stack with Docker

Starts the API together with its own PostgreSQL container:

```bash
docker compose up -d --build
# or
./start.sh
```

The Docker database has **no volume** — its data is wiped on `docker compose down` — and it is not exposed on a host port (the API reaches it as `db:5432`).

### Services & Ports

| Service | URL |
|---|---|
| API | http://localhost:8001 |
| Swagger docs | http://localhost:8001/docs |
| PostgreSQL (local dev) | localhost:5433 |

---

## Common Commands

```bash
# Server
uv run dev                                   # dev server with hot reload

# Migrations
uv run alembic upgrade head                  # apply all migrations
uv run alembic revision --autogenerate -m "message"   # generate a migration
uv run alembic downgrade -1                  # roll back one migration

# Database seeding
uv run seed                                  # seed test data
uv run seed --clear                          # clear and reseed
uv run reset-db                              # full reset (asks for confirmation)

# Users
uv run make-admin <username or email>        # make an existing user a super_admin
```

Inside Docker, prefix with `docker compose exec api`, e.g.:

```bash
docker compose exec api uv run alembic upgrade head
```

---

## Authentication

- **JWT** (HS256): access token (30 min) + refresh token (7 days). Obtain tokens via `POST /api/auth/login` or `/api/auth/register`.
- **API keys** (M2M): create via `POST /api/auth/api-keys`, then send on requests using the `X-API-Key` header. Keys carry scopes (`read` / `write` / `delete`) and an optional expiry. Endpoints that accept keys take **either** a JWT or a key — the Bearer token wins when both are present, and scopes are enforced only for key-authenticated requests.

### Roles

| Role | Can |
|---|---|
| `super_admin` | Everything, including any user's forms and submissions, and user administration |
| `form_creator` | Create and manage their own forms (the role every new account gets) |
| `viewer` | Read only: their forms and submissions, and API keys with the `read` scope. No form authoring, AI generation, or Excel import (the public Excel preview still works) |
| `org_admin` | Reserved for organizations; can't be assigned yet |

Registration always creates a `form_creator`. To get the first `super_admin`, register an account and run `uv run make-admin <username or email>`. From then on, a `super_admin` manages users through the API (JWT only):

| Endpoint | Purpose |
|---|---|
| `GET /api/admin/users` | List all users |
| `GET /api/admin/users/{id}` | Get one user |
| `PUT /api/admin/users/{id}/role` | Change a user's role (`{"role": "viewer"}`) |
| `POST /api/admin/users/{id}/deactivate` | Deactivate an account: no login, refresh, or API keys |
| `POST /api/admin/users/{id}/activate` | Reactivate an account |

Changes apply on the user's next request, including to tokens and keys they already have. An admin can't change their own role or deactivate themselves.

## Environment Variables

Copy `env.template` to `.env`. Key variables:

| Variable | Description |
|---|---|
| `DB_USER`, `DB_PASSWORD`, `DB_HOST`, `DB_PORT`, `DB_NAME` | PostgreSQL connection |
| `DB_ECHO` | Log every SQL statement (default `false`; dev only) |
| `SECRET_KEY` | JWT signing key — **required, no default**; at least 32 characters |
| `AUTH_RATE_LIMIT_REQUESTS`, `AUTH_RATE_LIMIT_WINDOW_SECONDS` | Per-IP limit on login and registration (default 10 per 60 s) |
| `EXCEL_IMPORT_MAX_BYTES` | Max Excel upload size (default 1 MiB) |
| `AI_TIMEOUT_SECONDS` | How long to wait for the AI provider (default 120) |
| `ACCESS_TOKEN_EXPIRE_MINUTES`, `REFRESH_TOKEN_EXPIRE_DAYS` | JWT lifetimes |
| `AI_API_KEY` | API key for the AI provider (optional; a local Ollama needs none) |
| `AI_BASE_URL`, `AI_MODEL` | AI provider endpoint and model (OpenAI-compatible; defaults to Gemini, e.g. `http://localhost:11434/v1/` and `gemma4:e4b` for Ollama) |
| `AI_REASONING_EFFORT` | `none`/`low`/`medium`/`high`, for models that think before answering (unset: provider default; `none` makes gemma4 much faster) |

---

## API Documentation

Interactive OpenAPI docs are available at **http://localhost:8001/docs** while the server is running.
