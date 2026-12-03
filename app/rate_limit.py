"""Per-IP sliding-window rate limiter and single-turn FAQ cache."""

from __future__ import annotations

import math
import time
from collections import OrderedDict, deque
from collections.abc import Callable


class RateLimiter:
    """In-memory per-IP sliding-window rate limiter."""

    def __init__(
        self,
        max_requests: int,
        window_seconds: int,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._max_requests = max_requests
        self._window_seconds = window_seconds
        self._clock = clock
        self._buckets: dict[str, deque[float]] = {}

    def check(self, key: str) -> tuple[bool, int]:
        """Return (allowed, retry_after_seconds)."""
        now = self._clock()
        cutoff = now - self._window_seconds
        bucket = self._buckets.get(key)
        if bucket is None:
            bucket = deque()
            self._buckets[key] = bucket

        while bucket and bucket[0] <= cutoff:
            bucket.popleft()

        if len(bucket) >= self._max_requests:
            retry_after = max(1, math.ceil(self._window_seconds - (now - bucket[0])))
            return False, retry_after

        bucket.append(now)

        # Opportunistic cleanup to avoid unbounded IP map growth
        if len(self._buckets) > 2048:
            stale_keys = [k for k, q in self._buckets.items() if not q or q[-1] <= cutoff]
            for k in stale_keys:
                self._buckets.pop(k, None)

        return True, 0


class FaqCache:
    """TTL + LRU cache for single-turn (no history) FAQ prompts."""

    def __init__(
        self,
        ttl_seconds: int,
        max_entries: int,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._ttl_seconds = ttl_seconds
        self._max_entries = max_entries
        self._clock = clock
        self._store: OrderedDict[str, tuple[float, str, str]] = OrderedDict()

    @staticmethod
    def _normalize(prompt: str) -> str:
        return " ".join(prompt.strip().lower().split())

    def get(self, prompt: str) -> tuple[str, str] | None:
        key = self._normalize(prompt)
        entry = self._store.get(key)
        if entry is None:
            return None
        expires_at, reply, model = entry
        if self._clock() >= expires_at:
            self._store.pop(key, None)
            return None
        self._store.move_to_end(key)
        return reply, model

    def set(self, prompt: str, reply: str, model: str) -> None:
        if self._ttl_seconds <= 0 or self._max_entries <= 0:
            return
        key = self._normalize(prompt)
        expires_at = self._clock() + self._ttl_seconds
        self._store[key] = (expires_at, reply, model)
        self._store.move_to_end(key)
        while len(self._store) > self._max_entries:
            self._store.popitem(last=False)
