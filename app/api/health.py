"""Readiness endpoint. Reports dependency status without internal details.

Ready (200) only when every dependency in use is reachable; otherwise 503 with per-dependency
status. Ollama is checked only when LLM_PROVIDER or EMBEDDING_PROVIDER is "ollama". Cloud
providers are not called here: a probe would spend quota on every health check, and their
failures already surface as 503s on the requests that use them.
"""

from typing import Literal

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from app.core.db import database_is_ready
from app.llm.registry import Providers

router = APIRouter()

CheckStatus = Literal["ok", "unavailable"]


class HealthResponse(BaseModel):
    status: CheckStatus
    db: CheckStatus
    ollama: CheckStatus | Literal["not_used"]
    llm_provider: str
    embedding_provider: str


def _status(ok: bool) -> CheckStatus:
    return "ok" if ok else "unavailable"


@router.get("/health", response_model=HealthResponse, responses={503: {"model": HealthResponse}})
def health(request: Request) -> JSONResponse:
    providers: Providers = request.app.state.providers
    db_ok = database_is_ready(request.app.state.engine)
    ollama_ok = providers.ollama.is_ready() if providers.ollama is not None else None
    all_ok = db_ok and ollama_ok is not False
    body = HealthResponse(
        status=_status(all_ok),
        db=_status(db_ok),
        ollama="not_used" if ollama_ok is None else _status(ollama_ok),
        llm_provider=providers.chat.name,
        embedding_provider=providers.embeddings.name,
    )
    return JSONResponse(body.model_dump(), status_code=200 if all_ok else 503)
