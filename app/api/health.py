"""Readiness endpoint. Reports dependency status without internal details."""

from typing import Literal

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from app.core.db import database_is_ready

router = APIRouter()

CheckStatus = Literal["ok", "unavailable"]


class HealthResponse(BaseModel):
    status: CheckStatus
    db: CheckStatus


@router.get("/health", response_model=HealthResponse, responses={503: {"model": HealthResponse}})
def health(request: Request) -> JSONResponse:
    db_ok = database_is_ready(request.app.state.engine)
    body = HealthResponse(
        status="ok" if db_ok else "unavailable",
        db="ok" if db_ok else "unavailable",
    )
    return JSONResponse(body.model_dump(), status_code=200 if db_ok else 503)
