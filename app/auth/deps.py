"""FastAPI dependencies for authentication, CSRF and role checks.

Every protected route depends on `get_current_user` (directly or through `require_role`). For
state-changing methods it also checks the CSRF token, so a new POST/PUT/PATCH/DELETE endpoint is
protected by default and cannot forget the check.
"""

from __future__ import annotations

import hmac
from collections.abc import Callable
from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy import Engine

from app.auth.principal import Principal, Role, load_principal
from app.auth.sessions import CSRF_HEADER, SESSION_COOKIE
from app.core.errors import AppError

SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})


class NotAuthenticatedError(AppError):
    status_code = 401
    code = "unauthorized"


class ForbiddenError(AppError):
    status_code = 403
    code = "forbidden"


def get_engine(request: Request) -> Engine:
    engine: Engine = request.app.state.engine
    return engine


def get_current_user(request: Request) -> Principal:
    token = request.cookies.get(SESSION_COOKIE)
    if not token:
        raise NotAuthenticatedError("Not signed in.")
    with get_engine(request).connect() as conn:
        principal = load_principal(conn, token)
    if principal is None:
        raise NotAuthenticatedError("Not signed in.")
    if request.method not in SAFE_METHODS:
        sent = request.headers.get(CSRF_HEADER, "")
        if not hmac.compare_digest(sent.encode(), principal.csrf_token.encode()):
            raise ForbiddenError("Missing or invalid CSRF token.")
    request.state.principal = principal  # read by the access-log middleware (IDs only)
    return principal


CurrentUser = Annotated[Principal, Depends(get_current_user)]


def require_role(*roles: Role) -> Callable[[Principal], Principal]:
    """Dependency that allows only the given roles (403 otherwise). There is no bypass role."""
    if not roles:
        raise ValueError("require_role needs at least one role")
    allowed = frozenset(roles)

    def check(principal: CurrentUser) -> Principal:
        if principal.role not in allowed:
            raise ForbiddenError("You do not have access to this resource.")
        return principal

    return check
