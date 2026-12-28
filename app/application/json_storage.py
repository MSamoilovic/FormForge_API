"""What PostgreSQL's JSONB can't store, refused before it reaches the database."""

import math
from typing import Any

from app.application.errors import BusinessRuleError


def ensure_storable_json(value: Any) -> None:
    """Raise BusinessRuleError if JSONB would refuse `value`.

    Python's JSON parser accepts three things JSONB doesn't: the null
    character, unpaired surrogates (`"\\ud800"`) and NaN/Infinity. Without
    this check they'd surface as a database error, so a 500.
    """
    # A stack instead of recursion: the nesting depth is up to the client.
    pending = [value]
    while pending:
        item = pending.pop()
        if isinstance(item, dict):
            pending.extend(item.keys())
            pending.extend(item.values())
        elif isinstance(item, list | tuple):
            pending.extend(item)
        elif isinstance(item, str):
            if any(c == "\0" or "\ud800" <= c <= "\udfff" for c in item):
                raise BusinessRuleError(
                    "Text contains characters that can't be stored "
                    "(null character or unpaired surrogate)"
                )
        elif isinstance(item, float) and not math.isfinite(item):
            raise BusinessRuleError("Numbers must be finite (no NaN or Infinity)")
