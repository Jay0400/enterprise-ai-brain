"""Login throttling (S3): the parts that need no database. DB behaviour is in
tests/integration/test_auth_api.py."""

from __future__ import annotations

import hashlib

import pytest

from app.api.auth import TooManyLoginAttemptsError
from app.auth.throttle import email_key


def test_email_key_is_a_sha256_of_the_normalised_email() -> None:
    key = email_key("  Alice@Example.COM ")
    assert key == hashlib.sha256(b"alice@example.com").digest()
    assert len(key) == 32
    assert b"alice" not in key


def test_email_keys_differ_per_email() -> None:
    assert email_key("a@example.com") != email_key("b@example.com")


@pytest.mark.parametrize(
    ("retry_after_s", "wording"),
    [(1, "1 minute"), (60, "1 minute"), (61, "2 minutes"), (900, "15 minutes")],
)
def test_lockout_message_rounds_up_to_whole_minutes(retry_after_s: int, wording: str) -> None:
    err = TooManyLoginAttemptsError(retry_after_s)
    assert err.status_code == 429
    assert err.code == "too_many_requests"
    assert err.message == f"Too many failed sign-in attempts. Try again in {wording}."
    assert err.headers == {"Retry-After": str(retry_after_s)}
