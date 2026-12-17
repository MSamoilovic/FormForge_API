"""can_manage_form: who may modify a form and read its submissions."""

import pytest

from app.application.errors import PermissionDeniedError
from app.application.forms.access import (
    can_author_forms,
    can_manage_form,
    ensure_can_author_forms,
)
from app.domain.entities.user import UserRole
from tests.unit.factories import build_form, build_user


@pytest.mark.parametrize(
    ("owner_id", "user_id", "role", "allowed"),
    [
        (1, 1, UserRole.FORM_CREATOR, True),  # the owner
        (1, 2, UserRole.FORM_CREATOR, False),  # someone else
        (1, 2, UserRole.ORG_ADMIN, False),  # no org-wide rights yet
        (1, 2, UserRole.SUPER_ADMIN, True),  # super_admin manages everything
        (None, 1, UserRole.FORM_CREATOR, False),  # owner-less: nobody...
        (None, 1, UserRole.SUPER_ADMIN, True),  # ...except super_admin
    ],
    ids=[
        "owner",
        "other-user",
        "org-admin-of-other",
        "super-admin",
        "ownerless-user",
        "ownerless-super-admin",
    ],
)
def test_can_manage_form(
    owner_id: int | None, user_id: int, role: UserRole, allowed: bool
):
    form = build_form(1, owner_id=owner_id)
    assert can_manage_form(form, build_user(user_id, role=role)) is allowed


@pytest.mark.parametrize(
    ("role", "allowed"),
    [
        (UserRole.SUPER_ADMIN, True),
        (UserRole.ORG_ADMIN, True),
        (UserRole.FORM_CREATOR, True),
        (UserRole.VIEWER, False),
    ],
)
def test_can_author_forms(role: UserRole, allowed: bool):
    assert can_author_forms(build_user(1, role=role)) is allowed


def test_ensure_can_author_forms():
    ensure_can_author_forms(build_user(1))  # a form_creator passes
    with pytest.raises(PermissionDeniedError, match="role"):
        ensure_can_author_forms(build_user(1, role=UserRole.VIEWER))
