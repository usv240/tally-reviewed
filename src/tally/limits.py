"""A per-client limit on the calls that reach Amazon Bedrock Automated Reasoning.

The Well-Architected review (review/before, F10) found public endpoints with no rate limit, and
the outage simulator adds more of them, each of which can call the solver. So every call that can
reach the solver is counted per client: ten a minute, then HTTP 429 with Retry-After. Reads are
never counted, so a page polling a held question cannot limit itself.

The client is the right-most address in X-Forwarded-For. App Runner's proxy appends the address it
received the connection from, so that entry is the one a caller cannot write; anything to its left
came from the caller. Without the header (tests, local runs) it is the socket peer.

This is the per-client part of F10. A WAF web ACL with a rate-based rule on the App Runner service
is the review's next step and covers what an in-process limit cannot (many processes, many IPs).
"""

from __future__ import annotations

import threading
import time

from fastapi import HTTPException, Request

PER_MINUTE = 10


class Bucket:
    def __init__(self, per_minute: int = PER_MINUTE, clock=time.monotonic) -> None:
        self.capacity = per_minute
        self.rate = per_minute / 60.0
        self.clock = clock
        self._state: dict[str, tuple[float, float]] = {}
        self._lock = threading.Lock()

    def take(self, key: str) -> float:
        """Spend one token for `key`. Returns 0 if allowed, else the seconds until one is free."""
        now = self.clock()
        with self._lock:
            tokens, last = self._state.get(key, (float(self.capacity), now))
            tokens = min(self.capacity, tokens + (now - last) * self.rate)
            if tokens >= 1:
                self._state[key] = (tokens - 1, now)
                return 0.0
            self._state[key] = (tokens, now)
            return (1 - tokens) / self.rate


bucket = Bucket()


def client_ip(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for", "")
    hops = [h.strip() for h in forwarded.split(",") if h.strip()]
    if hops:
        return hops[-1]
    return request.client.host if request.client else "unknown"


def limited(request: Request) -> None:
    """FastAPI dependency for every endpoint that can call the solver."""
    wait = bucket.take(client_ip(request))
    if wait:
        retry = max(1, int(wait + 0.999))
        raise HTTPException(status_code=429, headers={"Retry-After": str(retry)}, detail={
            "error": "rate limited",
            "reason": f"{PER_MINUTE} checks a minute per visitor",
            "retry_after_s": retry,
        })
