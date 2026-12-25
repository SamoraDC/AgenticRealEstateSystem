"""Limits how many messages one client sends, because each one may spend a free quota."""

import time
from collections import deque
from collections.abc import Callable

_MANY_CLIENTS = 10_000


class RateLimiter:
    """A number of events for each client in a sliding window."""

    def __init__(
        self, limit: int, seconds: float = 60, clock: Callable[[], float] = time.monotonic
    ) -> None:
        self._limit = limit
        self._seconds = seconds
        self._clock = clock
        self._events: dict[str, deque[float]] = {}

    def wait(self, client: str) -> float:
        """Count one event, or return how many seconds are missing until the next one fits."""
        now = self._clock()
        if len(self._events) > _MANY_CLIENTS:
            self._forget_idle(now)
        events = self._events.setdefault(client, deque())
        while events and events[0] <= now - self._seconds:
            events.popleft()
        if len(events) >= self._limit:
            return events[0] + self._seconds - now
        events.append(now)
        return 0

    def _forget_idle(self, now: float) -> None:
        oldest = now - self._seconds
        self._events = {key: ev for key, ev in self._events.items() if ev and ev[-1] > oldest}
