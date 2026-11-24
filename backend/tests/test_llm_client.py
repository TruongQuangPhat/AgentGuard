"""The single OpenAI gateway: accounting, error mapping and import isolation (SPEC §4 rule 7)."""

import ast
from decimal import Decimal
from pathlib import Path
from typing import Any

import httpx
import openai
import pytest
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import ModelPrice
from app.enums import LLMPurpose
from app.llm.client import (
    LLMNotConfiguredError,
    LLMSchemaError,
    LLMTimeoutError,
    LLMUnavailableError,
    MockLLMClient,
    MockResponse,
    OpenAILLMClient,
    compute_cost_micro_usd,
)
from app.models import LLMCall

APP_DIR = Path(__file__).resolve().parents[1] / "app"
CLIENT_FILE = APP_DIR / "llm" / "client.py"


class Verdict(BaseModel):
    ok: bool


def call_kwargs(**overrides: Any) -> dict[str, Any]:
    kwargs: dict[str, Any] = {
        "purpose": LLMPurpose.JUDGE,
        "model": "test-model",
        "instructions": "Return ok.",
        "input": "hello",
        "schema": Verdict,
        "timeout_s": 10,
    }
    kwargs.update(overrides)
    return kwargs


# --- Import isolation -----------------------------------------------------------------------


def _imports_openai(path: Path) -> bool:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.Import) and any(
            a.name.split(".")[0] == "openai" for a in node.names
        ):
            return True
        if isinstance(node, ast.ImportFrom) and (node.module or "").split(".")[0] == "openai":
            return True
    return False


def test_only_llm_client_imports_openai() -> None:
    offenders = [
        str(path.relative_to(APP_DIR))
        for path in APP_DIR.rglob("*.py")
        if path != CLIENT_FILE and _imports_openai(path)
    ]
    assert offenders == []
    assert _imports_openai(CLIENT_FILE)


def test_only_llm_client_reads_openai_api_key() -> None:
    offenders = [
        str(path.relative_to(APP_DIR))
        for path in APP_DIR.rglob("*.py")
        if path != CLIENT_FILE
        and (
            "OPENAI_API_KEY" in path.read_text(encoding="utf-8")
            or "openai_api_key" in path.read_text(encoding="utf-8")
        )
    ]
    assert offenders == []


# --- Cost -------------------------------------------------------------------------------------


def test_cost_is_integer_micro_usd() -> None:
    prices = {"m": ModelPrice(input=Decimal("0.15"), output=Decimal("0.6"))}
    # 1000 x 0.15 + 500 x 0.6 = 150 + 300 = 450 micro-USD
    assert compute_cost_micro_usd("m", 1000, 500, prices) == 450
    assert compute_cost_micro_usd("m", 3, 0, prices) == 0  # 0.45 rounds to 0
    assert compute_cost_micro_usd("m", 4, 0, prices) == 1  # 0.6 rounds to 1
    assert isinstance(compute_cost_micro_usd("m", 10, 10, prices), int)


def test_unknown_model_is_charged_at_highest_price() -> None:
    prices = {
        "cheap": ModelPrice(input=Decimal(1), output=Decimal(2)),
        "pricey": ModelPrice(input=Decimal(5), output=Decimal(20)),
    }
    assert compute_cost_micro_usd("unknown", 10, 10, prices) == 10 * 5 + 10 * 20
    assert compute_cost_micro_usd("unknown", 10, 10, {}) == 0


# --- Accounting through the mock ---------------------------------------------------------------


async def test_mock_success_is_recorded(db: AsyncSession) -> None:
    client = MockLLMClient([MockResponse(Verdict(ok=True), input_tokens=1000, output_tokens=500)])

    result = await client.parse(**call_kwargs())

    assert result.parsed == Verdict(ok=True)
    assert (result.input_tokens, result.output_tokens) == (1000, 500)
    assert result.cost_micro_usd == 450  # prices from conftest: 0.15 / 0.6
    assert client.calls[0]["instructions"] == "Return ok."
    row = (await db.execute(select(LLMCall))).scalar_one()
    assert (row.purpose, row.model, row.ok) == ("judge", "test-model", True)
    assert (row.input_tokens, row.output_tokens, row.cost_micro_usd) == (1000, 500, 450)
    assert row.latency_ms >= 0


@pytest.mark.parametrize(
    "error", [LLMTimeoutError("t"), LLMUnavailableError("u"), LLMSchemaError("s")]
)
async def test_mock_failure_is_raised_and_recorded(db: AsyncSession, error: Exception) -> None:
    client = MockLLMClient([error])  # type: ignore[list-item]

    with pytest.raises(type(error)):
        await client.parse(**call_kwargs(purpose=LLMPurpose.PARSER))

    row = (await db.execute(select(LLMCall))).scalar_one()
    assert (row.purpose, row.ok, row.cost_micro_usd) == ("parser", False, 0)


async def test_missing_model_is_rejected_before_calling(db: AsyncSession) -> None:
    client = MockLLMClient([MockResponse(Verdict(ok=True))])
    with pytest.raises(LLMNotConfiguredError):
        await client.parse(**call_kwargs(model=""))
    assert client.calls == []


async def test_wrong_schema_from_backend_is_a_schema_error(db: AsyncSession) -> None:
    class Other(BaseModel):
        value: int

    client = MockLLMClient([MockResponse(Other(value=1))])
    with pytest.raises(LLMSchemaError):
        await client.parse(**call_kwargs())


# --- OpenAI client: request shape and error mapping (fake SDK, no network) --------------------


class _FakeUsage:
    input_tokens = 120
    output_tokens = 30


class _FakeResponse:
    def __init__(self, parsed: BaseModel | None) -> None:
        self.output_parsed = parsed
        self.usage = _FakeUsage()
        self.model = "test-model-2026-01-01"


class _FakeResponses:
    def __init__(self, outcome: Any) -> None:
        self.outcome = outcome
        self.kwargs: dict[str, Any] = {}

    async def parse(self, **kwargs: Any) -> Any:
        self.kwargs = kwargs
        if isinstance(self.outcome, BaseException):
            raise self.outcome
        return self.outcome


class _FakeSDK:
    def __init__(self, outcome: Any) -> None:
        self.responses = _FakeResponses(outcome)


_REQUEST = httpx.Request("POST", "https://api.openai.test/v1/responses")


def _status_error(cls: type[openai.APIStatusError], status: int) -> openai.APIStatusError:
    return cls("error", response=httpx.Response(status, request=_REQUEST), body=None)


async def test_openai_client_sends_structured_request(db: AsyncSession) -> None:
    sdk = _FakeSDK(_FakeResponse(Verdict(ok=True)))
    client = OpenAILLMClient(sdk_client=sdk)

    result = await client.parse(**call_kwargs(max_output_tokens=200, temperature=0.0))

    sent = sdk.responses.kwargs
    assert sent["model"] == "test-model"
    assert sent["text_format"] is Verdict
    assert sent["instructions"] == "Return ok."
    assert sent["timeout"] == 10
    assert sent["store"] is False
    assert sent["max_output_tokens"] == 200
    assert sent["temperature"] == 0.0
    assert "tools" not in sent
    assert result.parsed == Verdict(ok=True)
    assert result.model == "test-model-2026-01-01"
    assert (result.input_tokens, result.output_tokens) == (120, 30)
    # Priced by the configured name (0.15 / 0.6), stored under the served snapshot name.
    assert result.cost_micro_usd == 120 * 0.15 + 30 * 0.6
    row = (await db.execute(select(LLMCall))).scalar_one()
    assert (row.model, row.cost_micro_usd) == ("test-model-2026-01-01", 36)


@pytest.mark.parametrize(
    ("sdk_error", "expected"),
    [
        (openai.APITimeoutError(request=_REQUEST), LLMTimeoutError),
        (openai.APIConnectionError(request=_REQUEST), LLMUnavailableError),
        (_status_error(openai.InternalServerError, 500), LLMUnavailableError),
        (_status_error(openai.RateLimitError, 429), LLMUnavailableError),
        (_status_error(openai.BadRequestError, 400), LLMUnavailableError),
    ],
    ids=["timeout", "connection", "5xx", "rate-limit", "bad-request"],
)
async def test_openai_errors_are_mapped(
    db: AsyncSession, sdk_error: Exception, expected: type[Exception]
) -> None:
    client = OpenAILLMClient(sdk_client=_FakeSDK(sdk_error))
    with pytest.raises(expected):
        await client.parse(**call_kwargs())
    row = (await db.execute(select(LLMCall))).scalar_one()
    assert row.ok is False


async def test_refusal_or_empty_output_is_schema_error_and_tokens_are_recorded(
    db: AsyncSession,
) -> None:
    client = OpenAILLMClient(sdk_client=_FakeSDK(_FakeResponse(None)))
    with pytest.raises(LLMSchemaError):
        await client.parse(**call_kwargs())
    row = (await db.execute(select(LLMCall))).scalar_one()
    assert (row.ok, row.input_tokens, row.output_tokens) == (False, 120, 30)


async def test_missing_api_key_is_not_configured(db: AsyncSession) -> None:
    with pytest.raises(LLMNotConfiguredError):
        await OpenAILLMClient().parse(**call_kwargs())
