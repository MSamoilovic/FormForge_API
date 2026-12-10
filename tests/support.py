"""
Helpers shared by unit and e2e tests.

Passwords are generated at runtime instead of written as literals: they are
throwaway test values, and literals in the code are reported by secret
scanners (GitGuardian) as leaked credentials.
"""

import secrets


def make_password() -> str:
    """A random password that passes the API's strength rules
    (an uppercase letter, a lowercase letter and a digit, 8+ characters)."""
    return f"{secrets.token_urlsafe(12)}Aa1"


def make_weak_password() -> str:
    """A random password the API rejects: lowercase hex, no uppercase."""
    return secrets.token_hex(8)


def unique_name(prefix: str = "user") -> str:
    """A unique, valid username (lowercase letters, digits, underscores)."""
    return f"{prefix}_{secrets.token_hex(5)}"
