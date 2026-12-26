"""
What stands between the internet and the endpoints: response headers, a cap
on request bodies, and a limit on how often one person can start expensive
work.

The caller's real address behind a proxy is uvicorn's job (--proxy-headers
and FORWARDED_ALLOW_IPS, see docs/PRODUCTION.md), not this module's.

The middlewares are plain ASGI (see AuditRequestInfo in app.main for why).
"""
import logging
from typing import Callable

from fastapi import Depends, HTTPException, status

from app.core.config import settings

logger = logging.getLogger(__name__)

# The route that takes a file in the request body; everything else is JSON
UPLOAD_PATHS = ("/api/v1/files/upload",)


class SecurityHeaders:
    """Headers every answer carries. The API serves JSON and files, never pages."""

    def __init__(self, app):
        self.app = app
        headers = {
            "x-content-type-options": "nosniff",
            "x-frame-options": "DENY",
            "referrer-policy": "no-referrer",
            "permissions-policy": "camera=(), microphone=(), geolocation=()",
            # Nothing the API returns should load anything, be framed, or run
            "content-security-policy": "default-src 'none'; frame-ancestors 'none'",
            "cross-origin-resource-policy": "cross-origin",
        }
        if settings.ENVIRONMENT.lower() == "production":
            headers["strict-transport-security"] = "max-age=31536000; includeSubDomains"
        self.headers = [(name.encode(), value.encode()) for name, value in headers.items()]

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        # The interactive docs (development only) are a page that loads scripts
        docs = scope["path"] in ("/docs", "/redoc", "/openapi.json")

        async def send_with_headers(message):
            if message["type"] == "http.response.start":
                present = {name.lower() for name, _ in message.get("headers") or []}
                extra = [(n, v) for n, v in self.headers
                         if n not in present and not (docs and n == b"content-security-policy")]
                if b"cache-control" not in present:
                    # Answers hold one organization's data: no shared cache may keep them
                    extra.append((b"cache-control", b"no-store"))
                message = {**message, "headers": list(message.get("headers") or []) + extra}
            await send(message)

        await self.app(scope, receive, send_with_headers)


class BodyLimit:
    """
    413 for a request body larger than the route could ever need.

    A JSON request is a few kilobytes; without this, anyone could post
    gigabytes at any route and have them read into memory. Uploads have
    their own, larger limit.
    """

    def __init__(self, app):
        self.app = app

    def _limit(self, path: str) -> int:
        if path.startswith(UPLOAD_PATHS):
            # Multipart framing on top of the file itself
            return settings.MAX_UPLOAD_SIZE_BYTES + 1024 * 1024
        return settings.MAX_JSON_BODY_BYTES

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or scope["method"] in ("GET", "HEAD", "OPTIONS"):
            return await self.app(scope, receive, send)
        limit = self._limit(scope["path"])
        declared = None
        for name, value in scope.get("headers") or []:
            if name == b"content-length":
                try:
                    declared = int(value)
                except ValueError:
                    declared = None
        if declared is not None and declared > limit:
            return await self._refuse(send)

        seen = 0
        started = False

        async def counted_receive():
            nonlocal seen
            message = await receive()
            if message["type"] == "http.request":
                seen += len(message.get("body") or b"")
                if seen > limit:
                    # No Content-Length, or one that lied: stop reading
                    raise _TooLarge()
            return message

        async def tracking_send(message):
            nonlocal started
            if message["type"] == "http.response.start":
                started = True
            await send(message)

        try:
            await self.app(scope, counted_receive, tracking_send)
        except _TooLarge:
            if not started:
                await self._refuse(send)

    async def _refuse(self, send):
        body = b'{"detail":"Request body too large"}'
        await send({"type": "http.response.start", "status": 413,
                    "headers": [(b"content-type", b"application/json"),
                                (b"content-length", str(len(body)).encode())]})
        await send({"type": "http.response.body", "body": body})


class _TooLarge(Exception):
    pass


def throttle(name: str, per_minute: int) -> Callable:
    """
    A dependency that lets one person do `name` at most `per_minute` times a
    minute, for work that costs money or minutes of a worker: starting an
    analysis, uploading, exporting. Plan limits cap the month; this caps a
    script gone wrong, or a stolen session.

    Counted per person, in Redis. If Redis is down the request goes through:
    the limit protects capacity, and failing closed would take the product
    down with Redis.
    """
    from app.core.security import get_current_user, get_redis

    def check(current_user=Depends(get_current_user)):
        limit = max(1, int(per_minute * settings.THROTTLE_FACTOR))
        key = f"throttle:{name}:{current_user.id}"
        try:
            redis = get_redis()
            count = redis.incr(key)
            if count == 1:
                redis.expire(key, 60)
            elif redis.ttl(key) == -1:
                # A counter left without an expiry would lock the person out for good
                redis.expire(key, 60)
        except Exception as e:
            logger.warning(f"Throttle {name}: Redis unavailable, letting the request through: {e}")
            return
        if count > limit:
            from app.core.i18n import tr
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail=tr("Too many requests. Wait a minute and try again."),
                headers={"Retry-After": "60"},
            )

    return check
