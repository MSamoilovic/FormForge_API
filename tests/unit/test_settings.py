"""Settings: SECRET_KEY must not be a weak or example value."""

import pytest
from pydantic import ValidationError

from app.core.config import MIN_SECRET_KEY_LENGTH, PLACEHOLDER_SECRET_KEYS, Settings

DB = {
    "DB_USER": "u",
    "DB_PASSWORD": "p",
    "DB_HOST": "h",
    "DB_PORT": 5432,
    "DB_NAME": "n",
}


def _settings(secret_key: str) -> Settings:
    return Settings(_env_file=None, SECRET_KEY=secret_key, **DB)


@pytest.mark.parametrize(
    ("secret_key", "message"),
    [
        (next(iter(PLACEHOLDER_SECRET_KEYS)), "example value"),
        ("x" * (MIN_SECRET_KEY_LENGTH - 1), "at least 32 characters"),
    ],
    ids=["placeholder", "too-short"],
)
def test_weak_secret_keys_are_refused(secret_key: str, message: str):
    with pytest.raises(ValidationError, match=message):
        _settings(secret_key)


def test_a_strong_secret_key_is_accepted():
    key = "k" * MIN_SECRET_KEY_LENGTH
    assert key == _settings(key).SECRET_KEY
