import hmac
import math
import threading
import time

from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.requests import Request
from starlette.responses import JSONResponse, Response
from starlette.types import ASGIApp

FRONTEND_HEADER = "X-Frontend-Token"


class TokenBucket:
    """Per-client token bucket: `limit` requests per minute, refilled continuously."""

    def __init__(self, limit: int) -> None:
        self.limit = limit
        self.rate = limit / 60.0
        self.buckets: dict[str, tuple[float, float]] = {}
        self.lock = threading.Lock()
        self.last_sweep = time.monotonic()

    def take(self, key: str) -> tuple[bool, int, float]:
        now = time.monotonic()
        with self.lock:
            tokens, updated = self.buckets.get(key, (float(self.limit), now))
            tokens = min(float(self.limit), tokens + (now - updated) * self.rate)
            allowed = tokens >= 1
            if allowed:
                tokens -= 1
            self.buckets[key] = (tokens, now)
            if now - self.last_sweep > 300:
                self._sweep(now)
        retry_after = 0.0 if allowed else (1 - tokens) / self.rate
        return allowed, int(tokens), retry_after

    def _sweep(self, now: float) -> None:
        full_after = self.limit / self.rate
        self.buckets = {
            key: value for key, value in self.buckets.items() if now - value[1] < full_after
        }
        self.last_sweep = now


class RateLimitMiddleware(BaseHTTPMiddleware):
    def __init__(self, app: ASGIApp, limit: int, frontend_token: str | None) -> None:
        super().__init__(app)
        self.bucket = TokenBucket(limit)
        self.frontend_token = frontend_token or None

    def trusted(self, request: Request) -> bool:
        supplied = request.headers.get(FRONTEND_HEADER)
        return bool(
            self.frontend_token
            and supplied
            and hmac.compare_digest(supplied.encode(), self.frontend_token.encode())
        )

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        if not request.url.path.startswith("/v1") or self.trusted(request):
            return await call_next(request)
        client = request.client.host if request.client else "unknown"
        allowed, remaining, retry_after = self.bucket.take(client)
        headers = {
            "X-RateLimit-Limit": str(self.bucket.limit),
            "X-RateLimit-Remaining": str(max(remaining, 0)),
        }
        if not allowed:
            headers["Retry-After"] = str(max(1, math.ceil(retry_after)))
            return JSONResponse(
                {"detail": "rate limit exceeded, retry later"}, status_code=429, headers=headers
            )
        response = await call_next(request)
        response.headers.update(headers)
        return response
