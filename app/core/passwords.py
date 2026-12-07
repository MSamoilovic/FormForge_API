"""Password hashing (bcrypt). No web framework, no database."""

import bcrypt


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Verifies that a plain password matches the hash."""
    return bcrypt.checkpw(
        plain_password.encode("utf-8"), hashed_password.encode("utf-8")
    )


def get_password_hash(password: str) -> str:
    """Hashes a password using bcrypt."""
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")
