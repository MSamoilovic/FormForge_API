"""Access rules for forms, shared by the forms and submissions modules.

`auth` uses `can_author_forms` too, to keep a `viewer` from creating API keys
that could only fail (`write`/`delete` scopes), and the API layer uses
`ensure_can_author_forms` on routes that help author forms without saving
one (AI generation, Excel import).
"""

from app.application.errors import PermissionDeniedError
from app.domain.entities.form import Form
from app.domain.entities.user import User, UserRole


def can_author_forms(user: User) -> bool:
    """Whether `user`'s role allows creating, modifying or deleting forms.

    A `viewer` is read-only: it may not author forms, not even ones it owns
    (e.g. created before its role was lowered).
    """
    return user.role != UserRole.VIEWER


def ensure_can_author_forms(user: User) -> None:
    """Raise PermissionDeniedError unless `can_author_forms(user)`."""
    if not can_author_forms(user):
        raise PermissionDeniedError(
            "Your role does not allow creating or modifying forms"
        )


def can_manage_form(form: Form, user: User) -> bool:
    """Whether `user` may modify the form or read its submissions.

    The owner may; a `super_admin` may manage any form. Owner-less forms
    belong to no one, so only a `super_admin` can manage them. Modifying
    also needs `can_author_forms`; reading submissions does not.
    """
    if user.role == UserRole.SUPER_ADMIN:
        return True
    return form.owner_id is not None and form.owner_id == user.id
