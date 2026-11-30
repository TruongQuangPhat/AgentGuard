"""Logs never contain session keys, Authorization headers or API keys (invariant 11)."""

import logging
import sys
from collections.abc import Iterator

import httpx
import pytest

from app.log_config import RedactingFilter, configure_logging, redact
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


@pytest.fixture
def bare_logging() -> Iterator[None]:
    """Root and uvicorn loggers without handlers, restored afterwards."""
    names = ("", "uvicorn")
    saved = {n: (logging.getLogger(n).handlers[:], logging.getLogger(n).filters[:]) for n in names}
    level = logging.getLogger().level
    for n in names:
        logging.getLogger(n).handlers.clear()
    yield
    for n, (handlers, filters) in saved.items():
        logging.getLogger(n).handlers[:] = handlers
        logging.getLogger(n).filters[:] = filters
    logging.getLogger().setLevel(level)


def test_logs_go_to_stdout_and_stay_redacted(
    bare_logging: None, capsys: pytest.CaptureFixture[str]
) -> None:
    """D157: Railway tags stderr lines as errors, so app logs are written to stdout."""
    logging.getLogger().handlers.clear()  # pytest's capture handler is added at call time
    uvicorn_handler = logging.StreamHandler(sys.stderr)
    logging.getLogger("uvicorn").addHandler(uvicorn_handler)
    configure_logging("INFO")

    logging.getLogger("app.test").info("header Authorization: Bearer s3cr3t-value")
    logging.getLogger("uvicorn").info("uvicorn line with session_key=k3y-value")

    out, err = capsys.readouterr()
    assert uvicorn_handler.stream is sys.stdout
    assert "Authorization: [REDACTED]" in out or "Bearer [REDACTED]" in out
    assert "uvicorn line with session_key=[REDACTED]" in out
    assert "s3cr3t-value" not in out + err and "k3y-value" not in out + err
    assert err == ""
