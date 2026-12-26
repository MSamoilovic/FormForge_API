"""Password hashing (bcrypt). No web framework, no database."""

import bcrypt

# bcrypt uses only the first 72 bytes of a password. bcrypt 5 raises
# ValueError for anything longer (earlier versions cut it off silently), so
# both functions cut it off themselves: a long password at login is a wrong
# password, not a 500, and hashes made by bcrypt 4 still verify. New
# passwords are limited to this length by the API schemas.
MAX_PASSWORD_BYTES = 72


def _encode(password: str) -> bytes:
    return password.encode("utf-8")[:MAX_PASSWORD_BYTES]


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Verifies that a plain password matches the hash."""
    return bcrypt.checkpw(_encode(plain_password), hashed_password.encode("utf-8"))


def get_password_hash(password: str) -> str:
    """Hashes a password using bcrypt."""
    return bcrypt.hashpw(_encode(password), bcrypt.gensalt()).decode("utf-8")
