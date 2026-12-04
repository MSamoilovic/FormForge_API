"""Store API keys as SHA-256 hashes instead of plaintext

Revision ID: 0006_hash_api_keys
Revises: 0005_cascade_submissions
Create Date: 2026-12-03

API keys were stored in plaintext in api_keys.key, so anyone with read access
to the database (or a backup) could use them. Replace the column with
key_hash (sha256 hex, used for lookup) and key_prefix (first 11 characters,
e.g. "ff_AbCd1234", for display). Existing keys are hashed in place, so they
keep working.

Downgrade cannot recover the plaintext: it restores the `key` column with a
placeholder and deactivates every key, so they have to be recreated.
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0006_hash_api_keys"
down_revision: str | Sequence[str] | None = "0005_cascade_submissions"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Hash existing keys into key_hash/key_prefix, then drop the plaintext."""
    op.add_column("api_keys", sa.Column("key_hash", sa.String(64), nullable=True))
    op.add_column("api_keys", sa.Column("key_prefix", sa.String(11), nullable=True))

    # sha256() is built into PostgreSQL 11+; matches hashlib.sha256(key).hexdigest()
    op.execute(
        """
        UPDATE api_keys
        SET key_hash = encode(sha256(convert_to(key, 'UTF8')), 'hex'),
            key_prefix = left(key, 11)
        """
    )

    op.alter_column("api_keys", "key_hash", nullable=False)
    op.alter_column("api_keys", "key_prefix", nullable=False)
    op.create_index(op.f("ix_api_keys_key_hash"), "api_keys", ["key_hash"], unique=True)

    op.drop_index(op.f("ix_api_keys_key"), table_name="api_keys")
    op.drop_column("api_keys", "key")


def downgrade() -> None:
    """Restore the `key` column; the plaintext is gone, so keys are disabled."""
    op.add_column("api_keys", sa.Column("key", sa.String(), nullable=True))
    op.execute("UPDATE api_keys SET key = 'revoked_' || key_hash, is_active = false")
    op.alter_column("api_keys", "key", nullable=False)
    op.create_index(op.f("ix_api_keys_key"), "api_keys", ["key"], unique=True)

    op.drop_index(op.f("ix_api_keys_key_hash"), table_name="api_keys")
    op.drop_column("api_keys", "key_prefix")
    op.drop_column("api_keys", "key_hash")
