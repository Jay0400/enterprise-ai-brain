"""Login, logout, the current user and MCP tokens.

`/api/auth/login`, `/api/auth/logout`, `/api/me`, and `/api/auth/mcp-token` (GET status,
POST issue, DELETE revoke): a token for the stdio MCP server (`app.mcp_server`), scoped so it
is never accepted as a web session.
"""

from __future__ import annotations

import math
import secrets
from dataclasses import dataclass
from datetime import datetime, timedelta
from functools import cache
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel, ConfigDict, StringConstraints
from sqlalchemy import Connection, text

from app import mcp_server
from app.audit.writer import record_auth_event
from app.auth import throttle
from app.auth.deps import CurrentUser, NotAuthenticatedError, get_engine
from app.auth.passwords import hash_password, needs_rehash, verify_password
from app.auth.principal import GroupKind, Role
from app.auth.sessions import (
    SESSION_COOKIE,
    NewSession,
    create_session,
    revoke_session,
    revoke_token,
)
from app.core.config import Settings
from app.core.errors import AppError
from app.core.logging import get_logger

router = APIRouter(prefix="/api", tags=["auth"])
logger = get_logger("app.auth")

# One message for unknown email, wrong password and inactive user: never reveal which it was.
LOGIN_FAILED = "Incorrect email or password."


class UnsupportedMediaTypeError(AppError):
    status_code = 415
    code = "unsupported_media_type"


class TooManyLoginAttemptsError(AppError):
    status_code = 429
    code = "too_many_requests"

    def __init__(self, retry_after_s: int):
        minutes = max(1, math.ceil(retry_after_s / 60))
        unit = "minute" if minutes == 1 else "minutes"
        super().__init__(
            f"Too many failed sign-in attempts. Try again in {minutes} {unit}.",
            headers={"Retry-After": str(retry_after_s)},
        )


class LoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: Annotated[
        str, StringConstraints(strip_whitespace=True, to_lower=True, min_length=3, max_length=254)
    ]
    # The upper bound stops very long inputs from making each hash attempt expensive.
    password: Annotated[str, StringConstraints(min_length=1, max_length=1024)]


class TenantOut(BaseModel):
    slug: str
    name: str


class GroupOut(BaseModel):
    slug: str
    name: str
    kind: GroupKind


class MeResponse(BaseModel):
    user_id: int
    email: str
    name: str
    role: Role
    tenant: TenantOut
    groups: list[GroupOut]
    csrf_token: str
    session_expires_at: datetime


@cache
def _dummy_hash() -> str:
    """A hash to verify against when the email is unknown, so timing does not reveal it."""
    return hash_password(secrets.token_urlsafe(16))


def _require_json(request: Request) -> None:
    # A cross-site HTML form cannot send application/json without a CORS preflight, which this
    # API never grants. Together with SameSite=Lax this protects login, which has no CSRF token.
    content_type = request.headers.get("content-type", "").split(";", 1)[0].strip().lower()
    if content_type != "application/json":
        raise UnsupportedMediaTypeError("Send the request body as application/json.")


def _settings(request: Request) -> Settings:
    settings: Settings = request.app.state.settings
    return settings


def _request_id(request: Request) -> str | None:
    value = getattr(request.state, "request_id", None)
    return value if isinstance(value, str) else None


@dataclass(frozen=True)
class _LoginOk:
    user_id: int
    tenant_id: int
    session: NewSession


@dataclass(frozen=True)
class _LoginFailed:
    reason: Literal["unknown_email", "wrong_password", "inactive_user"]
    user_id: int | None


@dataclass(frozen=True)
class _LoginThrottled:
    retry_after_s: int


def _throttled_login(
    conn: Connection, body: LoginRequest, request: Request, settings: Settings
) -> _LoginOk | _LoginFailed | _LoginThrottled:
    """The login attempt behind the per-email throttle (see app.auth.throttle).

    A locked email gets no password check and no audit row, so a scripted attack adds at most
    `login_max_failures` audit rows per account per lockout window.
    """
    key = throttle.email_key(body.email)
    locked_s = throttle.seconds_locked(conn, key)
    if locked_s:
        return _LoginThrottled(locked_s)
    result = _attempt_login(conn, body, request, settings)
    if isinstance(result, _LoginFailed):
        throttle.record_failure(
            conn,
            key,
            max_failures=settings.login_max_failures,
            window_minutes=settings.login_lockout_minutes,
        )
    else:
        throttle.clear(conn, key)
    return result


def _attempt_login(
    conn: Connection, body: LoginRequest, request: Request, settings: Settings
) -> _LoginOk | _LoginFailed:
    user = conn.execute(
        text("SELECT id, tenant_id, password_hash, is_active FROM users WHERE email = :email"),
        {"email": body.email},
    ).first()
    if user is None:
        verify_password(_dummy_hash(), body.password)  # same work as for a real account
        return _LoginFailed("unknown_email", None)

    reason: Literal["wrong_password", "inactive_user"] | None = None
    if not verify_password(user.password_hash, body.password):
        reason = "wrong_password"
    elif not user.is_active:
        reason = "inactive_user"
    if reason is not None:
        record_auth_event(
            conn,
            event_type="auth.login_failed",
            tenant_id=user.tenant_id,
            user_id=user.id,
            request_id=_request_id(request),
            details={"reason": reason},
        )
        return _LoginFailed(reason, user.id)

    if needs_rehash(user.password_hash):
        conn.execute(
            text("UPDATE users SET password_hash = :h WHERE id = :id"),
            {"h": hash_password(body.password), "id": user.id},
        )
    old_token = request.cookies.get(SESSION_COOKIE)
    if old_token:
        revoke_token(conn, old_token)  # never keep two sessions alive through one browser
    session = create_session(conn, user.id, timedelta(minutes=settings.session_ttl_minutes))
    record_auth_event(
        conn,
        event_type="auth.login_success",
        tenant_id=user.tenant_id,
        user_id=user.id,
        request_id=_request_id(request),
    )
    return _LoginOk(user_id=user.id, tenant_id=user.tenant_id, session=session)


@router.post("/auth/login", status_code=204, dependencies=[Depends(_require_json)])
def login(body: LoginRequest, request: Request) -> Response:
    settings = _settings(request)
    # The transaction commits before any 401 is raised, so failed attempts stay audited.
    with get_engine(request).begin() as conn:
        result = _throttled_login(conn, body, request, settings)

    if isinstance(result, _LoginThrottled):
        logger.warning("login_throttled", retry_after_s=result.retry_after_s)
        raise TooManyLoginAttemptsError(result.retry_after_s)
    if isinstance(result, _LoginFailed):
        # No email in logs: it is personal data. The audit row identifies known users.
        logger.info("login_failed", reason=result.reason, user_id=result.user_id)
        raise NotAuthenticatedError(LOGIN_FAILED)

    logger.info("login_success", user_id=result.user_id, tenant_id=result.tenant_id)
    response = Response(status_code=204)
    response.set_cookie(
        SESSION_COOKIE,
        result.session.token,
        max_age=settings.session_ttl_minutes * 60,
        path="/",
        httponly=True,
        secure=settings.session_cookie_secure,
        samesite="lax",
    )
    return response


@router.post("/auth/logout", status_code=204)
def logout(principal: CurrentUser, request: Request) -> Response:
    with get_engine(request).begin() as conn:
        revoke_session(conn, principal.session_id)
        record_auth_event(
            conn,
            event_type="auth.logout",
            tenant_id=principal.tenant_id,
            user_id=principal.user_id,
            request_id=_request_id(request),
        )
    logger.info("logout", user_id=principal.user_id, tenant_id=principal.tenant_id)
    response = Response(status_code=204)
    response.delete_cookie(
        SESSION_COOKIE,
        path="/",
        httponly=True,
        secure=_settings(request).session_cookie_secure,
        samesite="lax",
    )
    return response


@router.get("/me", response_model=MeResponse)
def me(principal: CurrentUser, response: Response) -> MeResponse:
    response.headers["Cache-Control"] = "no-store"
    return MeResponse(
        user_id=principal.user_id,
        email=principal.email,
        name=principal.name,
        role=principal.role,
        tenant=TenantOut(slug=principal.tenant_slug, name=principal.tenant_name),
        groups=[GroupOut(slug=g.slug, name=g.name, kind=g.kind) for g in principal.groups],
        csrf_token=principal.csrf_token,
        session_expires_at=principal.session_expires_at,
    )


class McpTokenStatus(BaseModel):
    active: bool
    expires_at: datetime | None
    command: str
    token_env: str


class McpTokenOut(BaseModel):
    token: str  # shown once; only its hash is stored
    expires_at: datetime
    command: str
    token_env: str


_ACTIVE_MCP = text(
    """
    SELECT max(expires_at) FROM sessions
    WHERE user_id = :user_id AND scope = 'mcp' AND revoked_at IS NULL AND expires_at > now()
    """
)
_REVOKE_MCP = text(
    """
    UPDATE sessions SET revoked_at = now()
    WHERE user_id = :user_id AND scope = 'mcp' AND revoked_at IS NULL
    """
)


@router.get("/auth/mcp-token", response_model=McpTokenStatus)
def mcp_token_status(
    principal: CurrentUser, request: Request, response: Response
) -> McpTokenStatus:
    response.headers["Cache-Control"] = "no-store"
    with get_engine(request).connect() as conn:
        expires_at = conn.execute(_ACTIVE_MCP, {"user_id": principal.user_id}).scalar_one()
    return McpTokenStatus(
        active=expires_at is not None,
        expires_at=expires_at,
        command=mcp_server.COMMAND,
        token_env=mcp_server.TOKEN_ENV,
    )


@router.post("/auth/mcp-token", response_model=McpTokenOut, status_code=201)
def issue_mcp_token(principal: CurrentUser, request: Request, response: Response) -> McpTokenOut:
    """A new MCP token for the signed-in user (any role). It replaces the user's previous MCP
    token, carries the same permissions as the user (checked again on every tool call) and
    expires with the normal session lifetime."""
    ttl = timedelta(minutes=_settings(request).session_ttl_minutes)
    with get_engine(request).begin() as conn:
        conn.execute(_REVOKE_MCP, {"user_id": principal.user_id})
        session = create_session(conn, principal.user_id, ttl, scope="mcp")
        record_auth_event(
            conn,
            event_type="auth.login_success",
            tenant_id=principal.tenant_id,
            user_id=principal.user_id,
            request_id=_request_id(request),
            details={"channel": "mcp", "token_issued": True},
        )
    logger.info("mcp_token_issued", user_id=principal.user_id, tenant_id=principal.tenant_id)
    response.headers["Cache-Control"] = "no-store"
    return McpTokenOut(
        token=session.token,
        expires_at=session.expires_at,
        command=mcp_server.COMMAND,
        token_env=mcp_server.TOKEN_ENV,
    )


@router.delete("/auth/mcp-token", status_code=204)
def revoke_mcp_token(principal: CurrentUser, request: Request) -> Response:
    with get_engine(request).begin() as conn:
        revoked = conn.execute(_REVOKE_MCP, {"user_id": principal.user_id}).rowcount
        if revoked:
            record_auth_event(
                conn,
                event_type="auth.logout",
                tenant_id=principal.tenant_id,
                user_id=principal.user_id,
                request_id=_request_id(request),
                details={"channel": "mcp", "revoked": revoked},
            )
    logger.info("mcp_token_revoked", user_id=principal.user_id, revoked=revoked)
    return Response(status_code=204)
