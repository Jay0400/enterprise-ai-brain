"""The MCP server's JSON-RPC handling, without a database (tool calls are in integration)."""

from __future__ import annotations

import io
import json
from typing import Any, cast

import pytest
from sqlalchemy import Engine

from app.llm.fake import HashingEmbeddings
from app.mcp_server import (
    INVALID_PARAMS,
    INVALID_REQUEST,
    METHOD_NOT_FOUND,
    PARSE_ERROR,
    PROTOCOL_VERSIONS,
    TOOL_NAME,
    McpServer,
    serve,
)


class _NoDatabase:
    def begin(self) -> Any:
        raise AssertionError("this call must not reach the database")

    connect = begin


@pytest.fixture
def server() -> McpServer:
    return McpServer(cast(Engine, _NoDatabase()), HashingEmbeddings(), "token")


def _request(method: str, params: object = None, msg_id: object = 1) -> dict[str, Any]:
    message: dict[str, Any] = {"jsonrpc": "2.0", "id": msg_id, "method": method}
    if params is not None:
        message["params"] = params
    return message


def _result(response: dict[str, Any] | None) -> dict[str, Any]:
    assert response is not None
    assert "error" not in response, response
    result: dict[str, Any] = response["result"]
    return result


def _error_code(response: dict[str, Any] | None) -> int:
    assert response is not None
    code: int = response["error"]["code"]
    return code


@pytest.mark.parametrize("version", PROTOCOL_VERSIONS)
def test_initialize_echoes_a_supported_version(server: McpServer, version: str) -> None:
    result = _result(server.handle(_request("initialize", {"protocolVersion": version})))
    assert result["protocolVersion"] == version
    assert result["capabilities"] == {"tools": {"listChanged": False}}
    assert result["serverInfo"]["name"] == "enterprise-ai-brain"


def test_initialize_offers_the_newest_version_for_an_unknown_one(server: McpServer) -> None:
    result = _result(server.handle(_request("initialize", {"protocolVersion": "2099-01-01"})))
    assert result["protocolVersion"] == PROTOCOL_VERSIONS[0]


def test_lists_one_read_only_tool(server: McpServer) -> None:
    [tool] = _result(server.handle(_request("tools/list")))["tools"]
    assert tool["name"] == TOOL_NAME
    assert tool["annotations"]["readOnlyHint"] is True
    assert tool["annotations"]["destructiveHint"] is False
    assert tool["inputSchema"]["required"] == ["query"]
    assert tool["inputSchema"]["additionalProperties"] is False


def test_ping_and_request_ids(server: McpServer) -> None:
    assert server.handle(_request("ping", msg_id="abc")) == {
        "jsonrpc": "2.0",
        "id": "abc",
        "result": {},
    }


def test_notifications_get_no_response(server: McpServer) -> None:
    assert server.handle({"jsonrpc": "2.0", "method": "notifications/initialized"}) is None
    assert server.handle({"jsonrpc": "2.0", "method": "tools/call", "params": {}}) is None


def test_client_responses_are_ignored(server: McpServer) -> None:
    assert server.handle({"jsonrpc": "2.0", "id": 9, "result": {}}) is None
    assert server.handle({"jsonrpc": "2.0", "id": 9, "error": {"code": 1}}) is None
    assert _error_code(server.handle({"jsonrpc": "2.0", "id": 9})) == INVALID_REQUEST


def test_unknown_method(server: McpServer) -> None:
    # Clients of the newer stateless protocol probe first, and fall back to initialize on -32601.
    assert _error_code(server.handle(_request("server/discover"))) == METHOD_NOT_FOUND
    assert _error_code(server.handle(_request("resources/list"))) == METHOD_NOT_FOUND


@pytest.mark.parametrize(
    "message",
    [
        [_request("ping")],  # batches were removed in 2025-06-18
        "ping",
        {"id": 1, "method": "ping"},  # no jsonrpc
        {"jsonrpc": "1.0", "id": 1, "method": "ping"},
        {"jsonrpc": "2.0", "id": True, "method": "ping"},
        {"jsonrpc": "2.0", "id": 1.5, "method": "ping"},
        {"jsonrpc": "2.0", "id": None, "method": "ping"},
    ],
)
def test_invalid_requests(server: McpServer, message: object) -> None:
    assert _error_code(server.handle(message)) == INVALID_REQUEST


def test_params_must_be_an_object(server: McpServer) -> None:
    assert _error_code(server.handle(_request("tools/list", [1]))) == INVALID_PARAMS


def test_unknown_tool_is_a_protocol_error(server: McpServer) -> None:
    response = server.handle(_request("tools/call", {"name": "delete_everything"}))
    assert _error_code(response) == INVALID_PARAMS


@pytest.mark.parametrize(
    "arguments",
    [
        None,
        {},
        {"query": ""},
        {"query": "   "},
        {"query": "x" * 1001},
        {"query": 42},
        {"query": "policy", "top_k": 0},
        {"query": "policy", "top_k": 11},
        {"query": "policy", "top_k": "3"},
        {"query": "policy", "tenant_id": 2},  # no way to widen the scope
        {"query": "policy", "user_id": 1},
    ],
)
def test_invalid_arguments_are_tool_errors_without_a_search(
    server: McpServer, arguments: object
) -> None:
    params: dict[str, Any] = {"name": TOOL_NAME}
    if arguments is not None:
        params["arguments"] = arguments
    result = _result(server.handle(_request("tools/call", params)))
    assert result["isError"] is True
    assert "Invalid arguments" in result["content"][0]["text"]


def test_serve_writes_one_line_per_response(server: McpServer) -> None:
    lines = [
        json.dumps(_request("initialize", {"protocolVersion": "2025-06-18"}, msg_id=1)) + "\n",
        json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}) + "\n",
        "\n",
        "{not json\n",
        json.dumps(_request("tools/list", msg_id=2)) + "\n",
    ]
    out = io.StringIO()
    serve(server, lines, out)
    responses = [json.loads(line) for line in out.getvalue().splitlines()]
    assert [r.get("id") for r in responses] == [1, None, 2]
    assert responses[1]["error"]["code"] == PARSE_ERROR
    assert "\r" not in out.getvalue()
