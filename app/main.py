from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.errors import register_exception_handlers
from app.api.v1.admin import router as admin_routes
from app.api.v1.ai import router as ai_routes
from app.api.v1.auth import router as auth_routes
from app.api.v1.form_import import router as form_import_routes
from app.api.v1.forms import router as form_routes
from app.api.v1.submissions import router as submission_routes
from app.core.body_limit import BodySizeLimitMiddleware
from app.core.config import settings
from app.core.error_middleware import UnhandledErrorMiddleware

app = FastAPI(
    title="FormForge API",
    description="Dynamic form builder API with AI integration and authentication",
    version="1.0.0",
)

register_exception_handlers(app)

# --- Middleware ---
# Starlette runs the last one added outermost. CORS is added last, so every
# response, including the 500 and 413 the middlewares below send themselves,
# passes through it and keeps its CORS headers: without them a browser
# reports a CORS failure instead of the actual error.

# An unhandled exception becomes a JSON 500 (innermost: it sees errors from
# the routes, not from the middlewares outside it).
app.add_middleware(UnhandledErrorMiddleware)

# Public submission endpoint: cap the payload so anonymous clients can't push
# arbitrarily large blobs into the database (full spam protection comes in D4).
app.add_middleware(
    BodySizeLimitMiddleware,
    max_bytes=settings.SUBMISSION_MAX_BYTES,
    path_pattern=r"/api/submissions/\d+/submissions/?",
)

# Excel uploads, including the public preview: openpyxl parses the whole file.
app.add_middleware(
    BodySizeLimitMiddleware,
    max_bytes=settings.EXCEL_IMPORT_MAX_BYTES,
    path_pattern=r"/api/forms/import/excel(/preview)?/?",
)

origins = [
    "http://localhost:4200",  # Angular default port
    "http://127.0.0.1:4200",
    "http://localhost:4500",
    "http://localhost:8001",
    "http://127.0.0.1:4500",
    "http://127.0.0.1:8001",
]
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth_routes, prefix="/api")
app.include_router(form_routes, prefix="/api/forms", tags=["Forms"])
app.include_router(form_import_routes, prefix="/api")
app.include_router(submission_routes, prefix="/api/submissions", tags=["Submissions"])
app.include_router(ai_routes, prefix="/api/ai", tags=["AI"])
app.include_router(admin_routes, prefix="/api")


@app.get("/api/health")
def read_root():
    """Checks whether the API is alive."""
    return {"status": "ok"}
