"""Seed submissions for existing forms (no-op)

Revision ID: 8295573d27c7
Revises: 0001_initial
Create Date: 2025-09-29 15:48:00

This revision used to insert test forms (with explicit ids 2, 4, 5) and
submissions. That left the ``forms`` id sequence behind the inserted rows, so
the next INSERT without an explicit id failed on a duplicate primary key.

Test data is now the job of ``app/database/seed.py`` (``uv run seed``).
The revision is kept as an empty step so the migration chain and databases
that already applied it stay valid. Sequences on those databases are realigned
by ``0004_reset_id_sequences``.
"""

from collections.abc import Sequence

# revision identifiers, used by Alembic.
revision: str = "8295573d27c7"
down_revision: str | Sequence[str] | None = "0001_initial"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Intentionally empty: test data lives in app/database/seed.py."""


def downgrade() -> None:
    """Intentionally empty: rows inserted by the old version are left alone."""
