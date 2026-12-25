"""Per-domain async rate limiter for polite scraping."""

from __future__ import annotations

import asyncio
import time
from collections import defaultdict, deque
from urllib.parse import urlparse


class DomainRateLimiter:
    """Sliding-window 60-second per-domain rate limiter."""

    def __init__(self, default_requests_per_min: int = 20) -> None:
        self._default_rpm = max(1, default_requests_per_min)
        self._windows: dict[str, deque[float]] = defaultdict(deque)
        self._locks: dict[str, asyncio.Lock] = defaultdict(asyncio.Lock)

    async def acquire(self, url: str, requests_per_min: int | None = None) -> None:
        """Wait if necessary until a request slot is available for the URL's domain."""
        domain = (urlparse(url).hostname or "default").lower()
        limit = max(1, requests_per_min or self._default_rpm)
        lock = self._locks[domain]

        async with lock:
            while True:
                now = time.monotonic()
                window = self._windows[domain]
                while window and now - window[0] >= 60.0:
                    window.popleft()

                if len(window) < limit:
                    window.append(now)
                    return

                sleep_seconds = max(0.05, 60.0 - (now - window[0]))
                await asyncio.sleep(sleep_seconds)
