"""Readiness endpoint. Reports dependency status without internal details.

Ready (200) only when every dependency is reachable; otherwise 503 with per-dependency status.
"""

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
    ollama: CheckStatus


def _status(ok: bool) -> CheckStatus:
    return "ok" if ok else "unavailable"


@router.get("/health", response_model=HealthResponse, responses={503: {"model": HealthResponse}})
def health(request: Request) -> JSONResponse:
    db_ok = database_is_ready(request.app.state.engine)
    ollama_ok = request.app.state.ollama.is_ready()
    all_ok = db_ok and ollama_ok
    body = HealthResponse(status=_status(all_ok), db=_status(db_ok), ollama=_status(ollama_ok))
    return JSONResponse(body.model_dump(), status_code=200 if all_ok else 503)
