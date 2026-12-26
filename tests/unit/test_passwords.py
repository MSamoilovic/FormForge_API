"""Password hashing: bcrypt reads only 72 bytes, and bcrypt 5 raises above."""

import bcrypt
import pytest

from app.core.passwords import MAX_PASSWORD_BYTES, get_password_hash, verify_password
from tests.support import make_password

# 3 bytes per character in UTF-8: 25 characters are 75 bytes.
LONG_NON_ASCII = "ž€" * 25


@pytest.mark.parametrize(
    "password", ["A" * 80 + "a1", LONG_NON_ASCII], ids=["ascii", "non-ascii"]
)
def test_long_passwords_do_not_raise(password: str):
    # Before: ValueError from bcrypt 5, a 500 on /login for anyone.
    hashed = get_password_hash(password)
    assert verify_password(password, hashed)
    assert not verify_password(password[:-1] + "!", get_password_hash(make_password()))


def test_only_the_first_72_bytes_count():
    base = "A" * MAX_PASSWORD_BYTES
    assert verify_password(base + "different tail", get_password_hash(base))


def test_hashes_from_bcrypt_4_still_verify():
    # bcrypt 4 cut long passwords to 72 bytes itself; such a hash must still
    # match the full password typed at login.
    password = "B1b" + "x" * 90
    old_hash = bcrypt.hashpw(password.encode()[:72], bcrypt.gensalt()).decode()
    assert verify_password(password, old_hash)
