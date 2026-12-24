"""Opaque keyset cursors: the sort key of the last item on a page, as URL-safe base64 JSON.

Keyset pagination stays correct while rows are added (no skipped or repeated rows, unlike
OFFSET). A cursor is not a secret and grants nothing: every query still filters by the caller's
tenant, so a cursor forged from another tenant's values only changes where the page starts.
"""

from __future__ import annotations

import base64
import binascii
import json
from typing import Any

from app.core.errors import AppError

MAX_CURSOR_CHARS = 512
BIGINT_MAX = 2**63 - 1  # Postgres bigint; larger ids would fail in SQL with a 500


class InvalidCursorError(AppError):
    status_code = 422
    code = "validation_error"

    def __init__(self) -> None:
        super().__init__("Invalid cursor.")


def encode_cursor(*values: str | int) -> str:
    raw = json.dumps(list(values), separators=(",", ":")).encode()
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


def decode_cursor(cursor: str, *types: type[str] | type[int]) -> tuple[Any, ...]:
    """The values encoded by `encode_cursor`, checked against `types` (422 otherwise)."""
    if len(cursor) > MAX_CURSOR_CHARS:
        raise InvalidCursorError
    try:
        raw = base64.urlsafe_b64decode(cursor + "=" * (-len(cursor) % 4))
        values = json.loads(raw)
    except (binascii.Error, ValueError) as exc:
        raise InvalidCursorError from exc
    if (
        not isinstance(values, list)
        or len(values) != len(types)
        # bool is an int subclass: reject it explicitly.
        or not all(type(v) is t for v, t in zip(values, types, strict=True))
        or any(type(v) is int and not 0 <= v <= BIGINT_MAX for v in values)
    ):
        raise InvalidCursorError
    return tuple(values)
