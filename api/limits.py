"""Protection for a public server whose only expensive operation is running the solver.

SlidingWindowLimiter: at most N requests per visitor per window.
SolveGate: at most N solves at the same time; extra requests are turned away instead of queuing up.
Both are plain Python so they can be tested without a web server or a database.
"""
from __future__ import annotations

import threading
import time
from collections import defaultdict, deque
from contextlib import contextmanager


class RateLimited(Exception):
    """429: this visitor is asking too often."""


class Busy(Exception):
    """503: the server is already doing as many solves as it allows."""


class SlidingWindowLimiter:
    def __init__(self, limit: int, window_seconds: float = 60.0, clock=time.monotonic):
        self.limit, self.window, self.clock = limit, window_seconds, clock
        self._hits: dict[str, deque] = defaultdict(deque)
        self._lock = threading.Lock()

    def check(self, key: str) -> None:
        if self.limit <= 0:
            return
        now = self.clock()
        with self._lock:
            hits = self._hits[key]
            while hits and now - hits[0] >= self.window:
                hits.popleft()
            if len(hits) >= self.limit:
                wait = int(self.window - (now - hits[0])) + 1
                raise RateLimited(f"Too many requests. Try again in about {wait} seconds.")
            hits.append(now)
            if len(self._hits) > 5000:  # forget visitors who have gone quiet
                for stale in [k for k, v in self._hits.items() if not v or now - v[-1] >= self.window]:
                    del self._hits[stale]


class SolveGate:
    def __init__(self, capacity: int):
        self._sem = threading.BoundedSemaphore(max(1, capacity))

    @contextmanager
    def slot(self):
        if not self._sem.acquire(blocking=False):
            raise Busy("The server is busy solving other requests. Please try again in a few seconds.")
        try:
            yield
        finally:
            self._sem.release()


def client_key(forwarded_for: str | None, host: str | None) -> str:
    """Who is asking. Behind a proxy (Render) the real address is the first entry of X-Forwarded-For.
    A visitor can forge that header, so this limits honest traffic and accidents, not a determined attacker."""
    if forwarded_for:
        first = forwarded_for.split(",")[0].strip()
        if first:
            return first
    return host or "unknown"


def effective_time_limit(requested: float, *, read_only: bool, demo_cap: float) -> float:
    return min(requested, demo_cap) if read_only else requested
