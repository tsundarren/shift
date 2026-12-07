from api.limits import Busy, RateLimited, SlidingWindowLimiter, SolveGate, client_key, effective_time_limit
import pytest


class Clock:
    def __init__(self):
        self.now = 0.0

    def __call__(self):
        return self.now


def test_the_limiter_allows_up_to_the_limit_and_then_says_when_to_retry():
    clock = Clock()
    limiter = SlidingWindowLimiter(3, 60, clock)
    for _ in range(3):
        limiter.check("a")
    with pytest.raises(RateLimited):
        limiter.check("a")
    try:
        limiter.check("a")
    except RateLimited as exc:
        assert "Try again in about 61 seconds" in str(exc)


def test_visitors_are_limited_separately():
    limiter = SlidingWindowLimiter(1, 60, Clock())
    limiter.check("a")
    limiter.check("b")
    with pytest.raises(RateLimited):
        limiter.check("a")


def test_the_window_slides():
    clock = Clock()
    limiter = SlidingWindowLimiter(2, 60, clock)
    limiter.check("a")
    clock.now = 30
    limiter.check("a")
    clock.now = 59.9
    with pytest.raises(RateLimited):
        limiter.check("a")
    clock.now = 60.0          # the first request has now aged out
    limiter.check("a")
    with pytest.raises(RateLimited):
        limiter.check("a")


def test_a_limit_of_zero_means_no_limit():
    limiter = SlidingWindowLimiter(0, 60, Clock())
    for _ in range(1000):
        limiter.check("a")


def test_quiet_visitors_are_forgotten_so_memory_stays_bounded():
    clock = Clock()
    limiter = SlidingWindowLimiter(5, 60, clock)
    for i in range(5001):
        limiter.check(f"visitor-{i}")
    clock.now = 120
    limiter.check("someone-new")
    assert len(limiter._hits) < 100


def test_the_gate_turns_requests_away_when_full_and_recovers():
    gate = SolveGate(2)
    with gate.slot():
        with gate.slot():
            with pytest.raises(Busy):
                with gate.slot():
                    pass
    with gate.slot():                 # both slots were released
        pass


def test_a_failure_inside_the_gate_still_frees_the_slot():
    gate = SolveGate(1)
    with pytest.raises(ValueError):
        with gate.slot():
            raise ValueError("boom")
    with gate.slot():
        pass


def test_client_key_prefers_the_first_forwarded_address():
    assert client_key("203.0.113.9, 10.0.0.2", "10.0.0.1") == "203.0.113.9"
    assert client_key(None, "10.0.0.1") == "10.0.0.1"
    assert client_key("", "10.0.0.1") == "10.0.0.1"
    assert client_key(None, None) == "unknown"


def test_the_demo_cap_applies_only_in_read_only_mode():
    assert effective_time_limit(30, read_only=True, demo_cap=3) == 3
    assert effective_time_limit(2, read_only=True, demo_cap=3) == 2
    assert effective_time_limit(30, read_only=False, demo_cap=3) == 30
