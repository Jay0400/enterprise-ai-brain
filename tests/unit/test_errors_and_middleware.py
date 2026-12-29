import json
from collections.abc import Callable, Iterator

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import BaseModel, ConfigDict

from app.core.config import Settings
from app.core.errors import AppError
from app.factory import create_app
from tests.conftest import UNREACHABLE_DB_URL

SECRET_INPUT = "do-not-echo-this-value"


class _StrictBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    question: str


def _add_test_routes(app: FastAPI) -> None:
    def raise_app_error() -> None:
        raise AppError("Document not found.", status_code=404, code="not_found")

    def raise_with_headers() -> None:
        raise AppError(
            "Slow down.", status_code=429, code="too_many_requests", headers={"Retry-After": "30"}
        )

    def raise_unexpected() -> None:
        raise RuntimeError("internal detail that must stay server-side")

    def strict_body(body: _StrictBody) -> dict[str, str]:
        return {"ok": body.question}

    app.add_api_route("/_test/app-error", raise_app_error, methods=["GET"])
    app.add_api_route("/_test/app-error-headers", raise_with_headers, methods=["GET"])
    app.add_api_route("/_test/boom", raise_unexpected, methods=["GET"])
    app.add_api_route("/_test/strict", strict_body, methods=["POST"])


@pytest.fixture
def client(make_settings: Callable[..., Settings]) -> Iterator[TestClient]:
    app = create_app(make_settings(UNREACHABLE_DB_URL))
    _add_test_routes(app)
    with TestClient(app) as test_client:
        yield test_client


def _assert_error_shape(body: dict[str, object], code: str) -> dict[str, object]:
    assert set(body) == {"error"}
    error = body["error"]
    assert isinstance(error, dict)
    assert error["code"] == code
    assert isinstance(error["message"], str)
    assert error["message"]
    assert isinstance(error["request_id"], str)
    return error


def test_app_error_uses_standard_shape_and_status(client: TestClient) -> None:
    response = client.get("/_test/app-error")
    assert response.status_code == 404
    error = _assert_error_shape(response.json(), "not_found")
    assert error["message"] == "Document not found."
    assert response.headers["X-Request-ID"] == error["request_id"]


def test_app_error_headers_reach_the_response(client: TestClient) -> None:
    response = client.get("/_test/app-error-headers")
    assert response.status_code == 429
    assert _assert_error_shape(response.json(), "too_many_requests")["message"] == "Slow down."
    assert response.headers["Retry-After"] == "30"


def test_unknown_route_returns_standard_404(client: TestClient) -> None:
    response = client.get("/no-such-route")
    assert response.status_code == 404
    _assert_error_shape(response.json(), "not_found")


def test_wrong_method_returns_405(client: TestClient) -> None:
    response = client.post("/_test/app-error")
    assert response.status_code == 405
    _assert_error_shape(response.json(), "method_not_allowed")


def test_validation_error_lists_fields_without_echoing_input(client: TestClient) -> None:
    response = client.post("/_test/strict", json={"question": "hi", "tenant_id": SECRET_INPUT})
    assert response.status_code == 422
    error = _assert_error_shape(response.json(), "validation_error")
    assert error["details"]
    assert SECRET_INPUT not in response.text


def test_unexpected_exception_returns_generic_500(client: TestClient) -> None:
    response = client.get("/_test/boom")
    assert response.status_code == 500
    error = _assert_error_shape(response.json(), "internal_error")
    assert "internal detail" not in response.text
    assert response.headers["X-Request-ID"] == error["request_id"]


def test_valid_incoming_request_id_is_reused(client: TestClient) -> None:
    response = client.get("/no-such-route", headers={"X-Request-ID": "abc-123"})
    assert response.headers["X-Request-ID"] == "abc-123"
    assert response.json()["error"]["request_id"] == "abc-123"


@pytest.mark.parametrize("bad_id", ["has spaces", "x" * 65, "semi;colon", "<script>"])
def test_invalid_incoming_request_id_is_replaced(client: TestClient, bad_id: str) -> None:
    response = client.get("/no-such-route", headers={"X-Request-ID": bad_id})
    assert response.headers["X-Request-ID"] != bad_id
    assert len(response.headers["X-Request-ID"]) == 32


def test_request_log_is_json_with_request_id_and_no_query_string(
    capsys: pytest.CaptureFixture[str], make_settings: Callable[..., Settings]
) -> None:
    # Build the app inside the test so the log handler binds to capsys's stdout.
    app = create_app(make_settings(UNREACHABLE_DB_URL))
    with TestClient(app) as client:
        capsys.readouterr()
        client.get("/no-such-route?email=someone@example.com", headers={"X-Request-ID": "req-42"})
    lines = [json.loads(line) for line in capsys.readouterr().out.splitlines() if line.strip()]
    request_lines = [line for line in lines if line.get("event") == "request"]
    assert len(request_lines) == 1
    entry = request_lines[0]
    assert entry["request_id"] == "req-42"
    assert entry["path"] == "/no-such-route"
    assert entry["status"] == 404
    assert entry["level"] == "info"
    assert "timestamp" in entry
    assert "someone@example.com" not in json.dumps(lines)


def test_oversized_json_body_is_rejected_before_parsing(client: TestClient) -> None:
    """T15: unauthenticated JSON routes buffer the body before auth runs, so the app caps it."""
    big = json.dumps({"question": "x" * (70 * 1024)})
    for path in ("/_test/strict", "/api/auth/login"):
        response = client.post(path, content=big, headers={"Content-Type": "application/json"})
        assert response.status_code == 413
        _assert_error_shape(response.json(), "payload_too_large")


def test_database_outage_is_503_and_logs_no_bound_values(
    capsys: pytest.CaptureFixture[str], make_settings: Callable[..., Settings]
) -> None:
    """T15: a database error must not write SQL parameters (here the email) into the logs."""
    app = create_app(make_settings(UNREACHABLE_DB_URL, db_connect_timeout_s=1))
    with TestClient(app) as client:
        capsys.readouterr()
        response = client.post(
            "/api/auth/login", json={"email": "someone@example.com", "password": SECRET_INPUT}
        )
    assert response.status_code == 503
    _assert_error_shape(response.json(), "service_unavailable")
    out = capsys.readouterr().out
    assert "db_unavailable" in out
    assert "someone@example.com" not in out
    assert SECRET_INPUT not in out
