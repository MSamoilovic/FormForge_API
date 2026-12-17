"""Route guards built on the application's role rules.

For routes that have no handler of their own to apply the rule (they help
author a form but don't save one), so they answer the same 403 as the
handlers do.
"""

from fastapi import Depends

from app.application.forms.access import ensure_can_author_forms
from app.core.security import get_current_user
from app.domain.entities.user import User


async def require_form_author(current_user: User = Depends(get_current_user)) -> User:
    """JWT user whose role may author forms; a `viewer` gets a 403."""
    ensure_can_author_forms(current_user)
    return current_user
