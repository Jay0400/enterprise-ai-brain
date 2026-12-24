"""Request context middleware: request IDs, one access-log line per request, last-resort 500s;
and a request body size limit."""

import re
import time
import uuid

import structlog
from starlette.datastructures import Headers, MutableHeaders
from starlette.exceptions import HTTPException
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.core.errors import error_response
from app.core.logging import get_logger

REQUEST_ID_HEADER = "X-Request-ID"
_VALID_REQUEST_ID = re.compile(r"[A-Za-z0-9._-]{1,64}")

logger = get_logger("app.request")


class BodyLimitMiddleware:
    """Caps request bodies before FastAPI buffers and parses them (it reads the body before
    running auth dependencies). The 413 is raised from inside the body read as an HTTPException,
    so the app's error handlers answer it in the standard JSON shape. Checks the declared
    Content-Length first and counts the bytes actually received as well (chunked uploads)."""

    def __init__(
        self, app: ASGIApp, default_limit: int, overrides: dict[tuple[str, str], int]
    ) -> None:
        self.app = app
        self.default_limit = default_limit
        self.overrides = overrides  # (method, path) -> limit, e.g. the streaming upload route

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        limit = self.overrides.get((scope["method"], scope["path"]), self.default_limit)
        declared = Headers(scope=scope).get("content-length", "")
        received = 0

        async def limited_receive() -> Message:
            nonlocal received
            if declared.isdigit() and int(declared) > limit:
                raise HTTPException(413)
            message = await receive()
            if message["type"] == "http.request":
                received += len(message.get("body", b""))
                if received > limit:
                    raise HTTPException(413)
            return message

        await self.app(scope, limited_receive, send)


class RequestContextMiddleware:
    """Pure ASGI middleware (avoids BaseHTTPMiddleware's streaming and contextvar pitfalls)."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        incoming = Headers(scope=scope).get(REQUEST_ID_HEADER)
        request_id = (
            incoming if incoming and _VALID_REQUEST_ID.fullmatch(incoming) else uuid.uuid4().hex
        )
        scope.setdefault("state", {})["request_id"] = request_id
        structlog.contextvars.clear_contextvars()
        structlog.contextvars.bind_contextvars(request_id=request_id)

        status_code = 500
        response_started = False
        start = time.perf_counter()

        async def send_with_request_id(message: Message) -> None:
            nonlocal status_code, response_started
            if message["type"] == "http.response.start":
                response_started = True
                status_code = message["status"]
                MutableHeaders(scope=message)[REQUEST_ID_HEADER] = request_id
            await send(message)

        try:
            await self.app(scope, receive, send_with_request_id)
        except Exception:
            logger.exception("unhandled_exception")
            if response_started:
                raise
            response = error_response(500, "internal_error", "Internal server error.", request_id)
            await response(scope, receive, send_with_request_id)
        finally:
            # Path only: query strings may contain personal data. Who: IDs only, never email.
            principal = scope["state"].get("principal")
            logger.info(
                "request",
                method=scope.get("method"),
                path=scope.get("path"),
                status=status_code,
                duration_ms=round((time.perf_counter() - start) * 1000, 1),
                user_id=getattr(principal, "user_id", None),
                tenant_id=getattr(principal, "tenant_id", None),
            )
            structlog.contextvars.clear_contextvars()
