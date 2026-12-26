"""
In-memory sliding-window rate limiting.

State lives in the process, so each uvicorn worker counts separately and the
counters reset on restart. That is enough to stop a single client from burning
through the AI quota; a shared Redis backend comes with spam protection (D4).
"""

import math
import time
from collections import defaultdict, deque
from collections.abc import Awaitable, Callable

from fastapi import Depends, HTTPException, Request, status

from app.core.security import get_current_user
from app.domain.entities.user import User


class SlidingWindowLimiter:
    def __init__(self, limit: int, window_seconds: float):
        self.limit = limit
        self.window = window_seconds
        self._hits: dict[str, deque[float]] = defaultdict(deque)

    def hit(self, key: str) -> float | None:
        """Record a hit for `key`.

        Returns None when the hit is allowed, otherwise the number of seconds
        until the oldest hit leaves the window (the hit is not recorded).
        """
        now = time.monotonic()
        hits = self._hits[key]
        while hits and hits[0] <= now - self.window:
            hits.popleft()

        if len(hits) >= self.limit:
            return hits[0] + self.window - now

        hits.append(now)
        return None

    def reset(self) -> None:
        self._hits.clear()


def rate_limit_per_user(
    limiter: SlidingWindowLimiter,
    authenticate: Callable[..., Awaitable[User]] = get_current_user,
):
    """Dependency factory: authenticate with a JWT and apply `limiter` per user.

    `authenticate` is the dependency that resolves the user (default
    `get_current_user`); one that also checks the user's role runs that check
    first, so a refused request doesn't use up the user's budget.

    Raises 429 with a `Retry-After` header once the user exceeds the limit.
    """

    async def checker(current_user: User = Depends(authenticate)) -> User:
        _hit_or_429(limiter, f"user:{current_user.id}")
        return current_user

    return checker


def rate_limit_per_ip(limiter: SlidingWindowLimiter):
    """Dependency factory for routes without a user (login, registration):
    apply `limiter` per client IP address.

    The address is the one the server sees. Behind a reverse proxy, run
    uvicorn with `--proxy-headers` and `--forwarded-allow-ips`, or every
    client shares the proxy's address and therefore one budget.

    Raises 429 with a `Retry-After` header once the address exceeds the limit.
    """

    async def checker(request: Request) -> None:
        host = request.client.host if request.client else "unknown"
        _hit_or_429(limiter, f"ip:{host}")

    return checker


def _hit_or_429(limiter: SlidingWindowLimiter, key: str) -> None:
    retry_after = limiter.hit(key)
    if retry_after is not None:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Rate limit exceeded. Try again later.",
            headers={"Retry-After": str(max(1, math.ceil(retry_after)))},
        )
