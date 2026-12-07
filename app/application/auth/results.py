"""Results of auth commands: what a handler returns besides plain entities."""

from dataclasses import dataclass

from app.domain.entities.api_key import APIKey
from app.domain.entities.user import User


@dataclass(frozen=True, slots=True)
class TokenPair:
    access_token: str
    refresh_token: str


@dataclass(frozen=True, slots=True)
class AuthResult:
    """A user who has just registered or logged in, with their tokens."""

    user: User
    tokens: TokenPair


@dataclass(frozen=True, slots=True)
class CreatedAPIKey:
    """A new API key. `plaintext_key` exists only here: the database keeps
    its hash, so this is the one chance to show it to the user."""

    api_key: APIKey
    plaintext_key: str
