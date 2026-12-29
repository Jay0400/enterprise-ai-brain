"""Centralized error handling: one JSON error shape and accurate status codes.

Shape: {"error": {"code": str, "message": str, "request_id": str | None, "details"?: list}}
"""

from http import HTTPStatus
from typing import Any, cast

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import OperationalError
from sqlalchemy.exc import TimeoutError as PoolTimeoutError
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.core.logging import get_logger

logger = get_logger("app.errors")

_CODES_BY_STATUS: dict[int, str] = {
    400: "bad_request",
    401: "unauthorized",
    403: "forbidden",
    404: "not_found",
    405: "method_not_allowed",
    409: "conflict",
    413: "payload_too_large",
    415: "unsupported_media_type",
    422: "validation_error",
    429: "too_many_requests",
    500: "internal_error",
    503: "service_unavailable",
}


class AppError(Exception):
    """Base class for expected, client-safe errors. The message is shown to the client."""

    status_code: int = 500
    code: str = "internal_error"

    def __init__(
        self,
        message: str,
        *,
        status_code: int | None = None,
        code: str | None = None,
        headers: dict[str, str] | None = None,
    ):
        super().__init__(message)
        self.message = message
        self.headers = headers or {}
        if status_code is not None:
            self.status_code = status_code
        if code is not None:
            self.code = code


def error_response(
    status_code: int,
    code: str,
    message: str,
    request_id: str | None,
    details: list[dict[str, Any]] | None = None,
) -> JSONResponse:
    body: dict[str, Any] = {"code": code, "message": message, "request_id": request_id}
    if details is not None:
        body["details"] = details
    return JSONResponse({"error": body}, status_code=status_code)


def _request_id(request: Request) -> str | None:
    value = getattr(request.state, "request_id", None)
    return value if isinstance(value, str) else None


def _phrase(status_code: int) -> str:
    try:
        return HTTPStatus(status_code).phrase + "."
    except ValueError:
        return "Request failed."


async def _handle_app_error(request: Request, exc: Exception) -> JSONResponse:
    err = cast(AppError, exc)  # handler is registered for AppError only
    response = error_response(err.status_code, err.code, err.message, _request_id(request))
    response.headers.update(err.headers)
    return response


async def _handle_http_exception(request: Request, exc: Exception) -> JSONResponse:
    http_exc = cast(StarletteHTTPException, exc)
    status = http_exc.status_code
    code = _CODES_BY_STATUS.get(status, "http_error")
    response = error_response(status, code, _phrase(status), _request_id(request))
    if http_exc.headers:
        response.headers.update(http_exc.headers)
    return response


async def _handle_validation_error(request: Request, exc: Exception) -> JSONResponse:
    # Deliberately omit the submitted input values: they may contain secrets or personal data.
    details = [
        {"loc": list(err.get("loc", ())), "msg": err.get("msg", ""), "type": err.get("type", "")}
        for err in cast(RequestValidationError, exc).errors()
    ]
    return error_response(
        422, "validation_error", "Request validation failed.", _request_id(request), details
    )


async def _handle_db_unavailable(request: Request, exc: Exception) -> JSONResponse:
    # Connection lost, statement timeout or pool exhausted: the service, not the request, failed.
    # Log the class only; driver messages can include SQL, host or user names.
    logger.warning("db_unavailable", error_type=type(exc).__name__)
    return error_response(
        503, "service_unavailable", "The database is unavailable.", _request_id(request)
    )


def register_error_handlers(app: FastAPI) -> None:
    app.add_exception_handler(AppError, _handle_app_error)
    app.add_exception_handler(StarletteHTTPException, _handle_http_exception)
    app.add_exception_handler(RequestValidationError, _handle_validation_error)
    app.add_exception_handler(OperationalError, _handle_db_unavailable)
    app.add_exception_handler(PoolTimeoutError, _handle_db_unavailable)
