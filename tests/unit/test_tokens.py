"""JWT creation and validation (app/core/tokens.py).

Pins the checks the app relies on, so a change of JWT library can't quietly
drop one: expiry, signature, algorithm and a required `exp`.
"""

import time
from datetime import timedelta

import jwt
import pytest

from app.core.config import settings
from app.core.tokens import (
    TokenError,
    create_access_token,
    create_refresh_token,
    decode_token,
)


def _sign(payload: dict, key: str | None = None, algorithm: str = "HS256") -> str:
    return jwt.encode(payload, key or settings.SECRET_KEY, algorithm=algorithm)


def _future() -> int:
    # time.time(), not utcnow().timestamp(): utcnow() is naive, and
    # .timestamp() would read it as local time.
    return int(time.time()) + 300


@pytest.mark.parametrize(
    ("create", "token_type"),
    [(create_access_token, "access"), (create_refresh_token, "refresh")],
    ids=["access", "refresh"],
)
def test_round_trip(create, token_type):
    payload = decode_token(create({"sub": "7"}))
    assert payload["sub"] == "7"
    assert payload["type"] == token_type
    assert payload["exp"] > payload["iat"]


def test_lifetimes_come_from_settings():
    # tokens.py builds `exp` from naive UTC datetimes (utcnow): they must
    # become real UTC timestamps, whatever the machine's time zone.
    now = time.time()
    access = decode_token(create_access_token({"sub": "1"}))
    refresh = decode_token(create_refresh_token({"sub": "1"}))
    assert access["exp"] - now == pytest.approx(
        settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60, abs=5
    )
    assert refresh["exp"] - now == pytest.approx(
        settings.REFRESH_TOKEN_EXPIRE_DAYS * 86400, abs=5
    )


def test_custom_expiry():
    token = create_access_token({"sub": "1"}, expires_delta=timedelta(seconds=90))
    assert decode_token(token)["exp"] - time.time() == pytest.approx(90, abs=5)


def test_expired_token_is_rejected():
    token = create_access_token({"sub": "1"}, expires_delta=timedelta(seconds=-1))
    with pytest.raises(TokenError):
        decode_token(token)


@pytest.mark.parametrize(
    "token",
    [
        "not.a.jwt",
        "",
        _sign({"sub": "1", "exp": _future()}, key="another-key-" + "x" * 32),
        _sign({"sub": "1", "exp": _future()}, algorithm="HS512"),
        jwt.encode({"sub": "1", "exp": _future()}, None, algorithm="none"),
        _sign({"sub": "1"}),  # no exp
    ],
    ids=["garbage", "empty", "wrong-key", "other-algorithm", "alg-none", "no-exp"],
)
def test_invalid_tokens_are_rejected(token):
    with pytest.raises(TokenError):
        decode_token(token)


def test_tampered_payload_is_rejected():
    header, _payload, signature = create_access_token({"sub": "1"}).split(".")
    forged = _sign({"sub": "2", "exp": _future()}).split(".")[1]
    with pytest.raises(TokenError):
        decode_token(f"{header}.{forged}.{signature}")
