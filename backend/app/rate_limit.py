import math
import time
from dataclasses import dataclass

from fastapi import HTTPException, Request

from app.config import settings


@dataclass
class TokenBucket:
    tokens: float
    last_updated: float


class TokenBucketRateLimiter:
    """
    In-memory Token Bucket rate limiter.
    - capacity: maximum burst tokens
    - refill_rate: tokens refilled per second
    """

    def __init__(
        self,
        capacity: float = 10.0,
        refill_rate: float = 10.0 / 60.0,
        bucket_ttl_seconds: float = 300.0,
    ) -> None:
        self.capacity = capacity
        self.refill_rate = refill_rate
        self.bucket_ttl_seconds = bucket_ttl_seconds
        self.buckets: dict[str, TokenBucket] = {}

    def _evict_stale(self, now: float) -> None:
        stale_keys = [
            k for k, b in self.buckets.items() if now - b.last_updated > self.bucket_ttl_seconds
        ]
        for k in stale_keys:
            del self.buckets[k]

    def check_and_consume(self, key: str, tokens: float = 1.0) -> tuple[bool, int]:
        now = time.monotonic()
        self._evict_stale(now)
        bucket = self.buckets.get(key)
        if bucket is None:
            bucket = TokenBucket(tokens=self.capacity, last_updated=now)
            self.buckets[key] = bucket

        elapsed = now - bucket.last_updated
        bucket.tokens = min(self.capacity, bucket.tokens + elapsed * self.refill_rate)
        bucket.last_updated = now

        if bucket.tokens >= tokens:
            bucket.tokens -= tokens
            return True, 0
        else:
            missing = tokens - bucket.tokens
            retry_after = max(1, math.ceil(missing / self.refill_rate))
            return False, retry_after

    def reset(self) -> None:
        self.buckets.clear()


# Default per-IP rate limiter for /api/fit: 10 requests per minute
fit_rate_limiter = TokenBucketRateLimiter(capacity=10.0, refill_rate=10.0 / 60.0)


def get_client_ip(request: Request, trusted_proxy_hops: int = 0) -> str:
    if trusted_proxy_hops > 0:
        forwarded = request.headers.get("x-forwarded-for")
        if forwarded:
            parts = [p.strip() for p in forwarded.split(",") if p.strip()]
            if parts:
                idx = max(0, len(parts) - trusted_proxy_hops)
                return parts[idx]
    if request.client and request.client.host:
        return request.client.host
    return "127.0.0.1"


def rate_limit_fit(request: Request) -> None:
    ip = get_client_ip(request, trusted_proxy_hops=settings.TRUSTED_PROXY_HOPS)
    allowed, retry_after = fit_rate_limiter.check_and_consume(ip)
    if not allowed:
        raise HTTPException(
            status_code=429,
            detail="Rate limit exceeded. Please try again later.",
            headers={"Retry-After": str(retry_after)},
        )
