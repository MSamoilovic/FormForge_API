"""Store form fields/rules and submission data as JSONB, index submissions

Revision ID: 0007_jsonb_submissions_index
Revises: 0006_hash_api_keys
Create Date: 2026-12-28

JSONB is stored parsed, so reading a key doesn't re-parse the whole document,
and it has the operators analytics needs. It doesn't keep the order of object
keys (array order, so the order of fields, is kept).

Every query on submissions is scoped to one form and lists newest first,
hence the index on (form_id, submitted_at); it also serves the cascade when a
form is deleted. There is no GIN index on `data`: it can't serve the ILIKE
filter or per-form aggregations, and it slows down every insert.

JSONB refuses the \\u0000 escape, which JSON accepted. If a row has one, the
upgrade fails and changes nothing; find such rows with
    SELECT id FROM submissions WHERE data::text LIKE '%\\u0000%';
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0007_jsonb_submissions_index"
down_revision: str | Sequence[str] | None = "0006_hash_api_keys"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_COLUMNS = (
    ("forms", "fields", False),
    ("forms", "rules", True),
    ("submissions", "data", False),
)


def upgrade() -> None:
    """Convert the columns to JSONB and add the index."""
    for table, column, nullable in _COLUMNS:
        op.alter_column(
            table,
            column,
            existing_type=sa.JSON(),
            type_=postgresql.JSONB(),
            existing_nullable=nullable,
            postgresql_using=f"{column}::jsonb",
        )
    op.create_index(
        "ix_submissions_form_id_submitted_at",
        "submissions",
        ["form_id", "submitted_at"],
    )


def downgrade() -> None:
    """Drop the index and convert the columns back to JSON."""
    op.drop_index("ix_submissions_form_id_submitted_at", table_name="submissions")
    for table, column, nullable in reversed(_COLUMNS):
        op.alter_column(
            table,
            column,
            existing_type=postgresql.JSONB(),
            type_=sa.JSON(),
            existing_nullable=nullable,
            postgresql_using=f"{column}::json",
        )
