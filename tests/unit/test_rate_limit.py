"""SlidingWindowLimiter: per-key sliding window, with a controllable clock."""

import pytest

from app.core import rate_limit
from app.core.rate_limit import SlidingWindowLimiter


class Clock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


@pytest.fixture
def clock(monkeypatch: pytest.MonkeyPatch) -> Clock:
    clock = Clock()
    monkeypatch.setattr(rate_limit.time, "monotonic", clock)
    return clock


def test_allows_up_to_the_limit_then_reports_the_wait(clock: Clock):
    limiter = SlidingWindowLimiter(limit=2, window_seconds=60)
    assert limiter.hit("u") is None
    clock.now += 10
    assert limiter.hit("u") is None
    clock.now += 5
    # The oldest hit (t=1000) leaves the window at t=1060; now is 1015.
    assert limiter.hit("u") == pytest.approx(45)


def test_a_rejected_hit_is_not_counted(clock: Clock):
    limiter = SlidingWindowLimiter(limit=1, window_seconds=60)
    limiter.hit("u")
    clock.now += 30
    assert limiter.hit("u") == pytest.approx(30)
    clock.now += 30
    # Had the rejected hit counted, the window would still be full.
    assert limiter.hit("u") is None


def test_hits_leave_the_window(clock: Clock):
    limiter = SlidingWindowLimiter(limit=2, window_seconds=60)
    limiter.hit("u")
    limiter.hit("u")
    clock.now += 60  # exactly one window later: both hits have expired
    assert limiter.hit("u") is None
    assert limiter.hit("u") is None
    assert limiter.hit("u") is not None


def test_keys_are_counted_separately(clock: Clock):
    limiter = SlidingWindowLimiter(limit=1, window_seconds=60)
    assert limiter.hit("a") is None
    assert limiter.hit("b") is None
    assert limiter.hit("a") is not None


def test_reset_clears_every_key(clock: Clock):
    limiter = SlidingWindowLimiter(limit=1, window_seconds=60)
    limiter.hit("a")
    limiter.hit("b")
    limiter.reset()
    assert limiter.hit("a") is None
    assert limiter.hit("b") is None
