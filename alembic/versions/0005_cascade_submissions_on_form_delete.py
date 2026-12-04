"""Cascade-delete submissions when their form is deleted

Revision ID: 0005_cascade_submissions
Revises: 0004_reset_id_sequences
Create Date: 2026-11-30

Deleting a form that had submissions failed with an IntegrityError (500):
the FK had no ON DELETE action and the ORM tried to null the NOT NULL
submissions.form_id. Recreate the FK with ON DELETE CASCADE.
"""

from collections.abc import Sequence

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0005_cascade_submissions"
down_revision: str | Sequence[str] | None = "0004_reset_id_sequences"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

FK_NAME = "submissions_form_id_fkey"


def upgrade() -> None:
    """Recreate submissions.form_id FK with ON DELETE CASCADE."""
    op.drop_constraint(FK_NAME, "submissions", type_="foreignkey")
    op.create_foreign_key(
        FK_NAME, "submissions", "forms", ["form_id"], ["id"], ondelete="CASCADE"
    )


def downgrade() -> None:
    """Restore the original FK without an ON DELETE action."""
    op.drop_constraint(FK_NAME, "submissions", type_="foreignkey")
    op.create_foreign_key(FK_NAME, "submissions", "forms", ["form_id"], ["id"])
