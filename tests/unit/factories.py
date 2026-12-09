"""Builders for unsaved entities used in unit tests."""

from typing import Any

from app.core.passwords import get_password_hash
from app.domain.entities.form import Form
from app.domain.entities.user import User, UserRole

_FIELDS = [
    {"id": "q", "type": "text", "label": "Question"},
    {"id": "n", "type": "number", "label": "Number"},
]


def build_user(
    user_id: int,
    *,
    role: UserRole = UserRole.FORM_CREATOR,
    password: str | None = None,
    hashed_password: str | None = None,
    is_active: bool = True,
    username: str | None = None,
) -> User:
    name = username or f"user{user_id}"
    return User(
        id=user_id,
        email=f"{name}@example.com",
        username=name,
        # bcrypt is slow on purpose (~0.2 s): hash only when a test needs a
        # password, and pass `hashed_password` to reuse one hash many times.
        hashed_password=hashed_password
        or (get_password_hash(password) if password else "!"),
        role=role,
        is_active=is_active,
    )


def build_form(form_id: int, owner_id: int | None, **overrides: Any) -> Form:
    values: dict[str, Any] = {
        "name": "Form",
        "description": "A description",
        "submitMessage": "Thanks",
        "fields": list(_FIELDS),
        "rules": [],
        "theme": {"primaryColor": "#123456"},
    }
    values.update(overrides)
    return Form(id=form_id, owner_id=owner_id, **values)
