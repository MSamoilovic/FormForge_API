"""Realign forms/submissions id sequences with existing rows

Revision ID: 0004_reset_id_sequences
Revises: 0003_add_submit_message
Create Date: 2026-11-30

Databases that applied the old 8295573d27c7 data migration have rows with
explicit ids while the serial sequence was never advanced, so the next INSERT
collides on the primary key. Move each sequence so the next value is
MAX(id) + 1 (or 1 for an empty table). Safe to run on any database.
"""

from collections.abc import Sequence

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0004_reset_id_sequences"
down_revision: str | Sequence[str] | None = "0003_add_submit_message"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TABLES = ("forms", "submissions")


def upgrade() -> None:
    """Set each sequence so nextval() returns MAX(id) + 1."""
    for table in TABLES:
        op.execute(
            f"SELECT setval(pg_get_serial_sequence('{table}', 'id'), "
            f"COALESCE((SELECT MAX(id) FROM {table}), 0) + 1, false)"
        )


def downgrade() -> None:
    """Nothing to undo: a realigned sequence is valid at every revision."""
