"""Logs never contain session keys, Authorization headers or API keys (invariant 11)."""

import logging

import httpx
import pytest

from app.log_config import RedactingFilter, redact
from tests.conftest import auth


@pytest.mark.parametrize(
    ("raw", "secret"),
    [
        ("Authorization: Bearer abc.DEF-123_xyz", "abc.DEF-123_xyz"),
        ("headers={'authorization': 'Bearer tok3n'}", "tok3n"),
        ('{"session_key": "k3y-value"}', "k3y-value"),
        ("session_key=k3y-value", "k3y-value"),
        ('{"payment_token": "eyJhbGciOi.sig"}', "eyJhbGciOi.sig"),
        ("using key sk-proj-AbCdEf0123456789", "AbCdEf0123456789"),
    ],
)
def test_redact_removes_secrets(raw: str, secret: str) -> None:
    redacted = redact(raw)
    assert secret not in redacted
    assert "[REDACTED]" in redacted


def test_filter_redacts_formatted_args() -> None:
    record = logging.LogRecord(
        "app", logging.INFO, __file__, 1, "header %s", ("Bearer s3cr3t-value",), None
    )
    RedactingFilter().filter(record)
    assert "s3cr3t-value" not in record.getMessage()


async def test_requests_do_not_log_the_session_key(
    client: httpx.AsyncClient, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)
    key = (await client.post("/session")).json()["session_key"]
    await client.get("/session", headers=auth(key))
    await client.get("/session", headers=auth(key + "-wrong"))
    await client.patch("/session", headers=auth(key), json={"protection_level": "bad"})

    assert key not in caplog.text
