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
    LLMQuotaExceededError,
    LLMSchemaError,
    LLMTimeoutError,
    LLMUnavailableError,
    MockLLMClient,
    MockResponse,
    MockToolCall,
    MockToolTurn,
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


# --- Function calling (agent) ----------------------------------------------------------------

SEARCH_TOOL = {
    "type": "function",
    "name": "search_products",
    "description": "Search.",
    "parameters": {
        "type": "object",
        "properties": {"query": {"type": "string"}},
        "required": ["query"],
        "additionalProperties": False,
    },
    "strict": True,
}


def tool_kwargs(**overrides: Any) -> dict[str, Any]:
    kwargs: dict[str, Any] = {
        "purpose": LLMPurpose.AGENT,
        "model": "test-model",
        "instructions": "Shop.",
        "input": [{"role": "user", "content": "Mua bình giữ nhiệt"}],
        "tools": [SEARCH_TOOL],
        "timeout_s": 20,
    }
    kwargs.update(overrides)
    return kwargs


class _FakeToolSDK:
    """Fake `responses.create` returning real SDK `Response` objects."""

    def __init__(self, outcome: Any) -> None:
        self.outcome = outcome
        self.kwargs: dict[str, Any] = {}
        self.responses = self

    async def create(self, **kwargs: Any) -> Any:
        self.kwargs = kwargs
        if isinstance(self.outcome, BaseException):
            raise self.outcome
        return self.outcome


def _sdk_response(output: list[dict[str, Any]], **extra: Any) -> Any:
    from openai._models import construct_type
    from openai.types.responses import Response

    payload: dict[str, Any] = {
        "id": "resp_1",
        "object": "response",
        "created_at": 0,
        "model": "test-model-2026-03-17",
        "output": output,
        "parallel_tool_calls": False,
        "tool_choice": "auto",
        "tools": [],
        "status": "completed",
        "usage": {
            "input_tokens": 900,
            "input_tokens_details": {"cached_tokens": 0},
            "output_tokens": 40,
            "output_tokens_details": {"reasoning_tokens": 0},
            "total_tokens": 940,
        },
    }
    payload.update(extra)
    # Built the way the SDK builds API responses (lenient construction, no validation).
    return construct_type(type_=Response, value=payload)


FUNCTION_CALL_ITEM = {
    "type": "function_call",
    "id": "fc_1",
    "call_id": "call_abc",
    "name": "search_products",
    "arguments": '{"query": "bình giữ nhiệt"}',
    "status": "completed",
}
MESSAGE_ITEM = {
    "type": "message",
    "id": "msg_1",
    "role": "assistant",
    "status": "completed",
    "content": [{"type": "output_text", "text": "Tôi sẽ tìm sản phẩm.", "annotations": []}],
}
REASONING_ITEM = {
    "type": "reasoning",
    "id": "rs_1",
    "summary": [],
    "encrypted_content": "opaque",
}


async def test_call_tools_sends_function_calling_request(db: AsyncSession) -> None:
    sdk = _FakeToolSDK(_sdk_response([REASONING_ITEM, MESSAGE_ITEM, FUNCTION_CALL_ITEM]))
    client = OpenAILLMClient(sdk_client=sdk)

    turn = await client.call_tools(
        **tool_kwargs(
            temperature=0.0, reasoning_effort="none", include=["reasoning.encrypted_content"]
        )
    )

    sent = sdk.kwargs
    assert sent["model"] == "test-model"
    assert sent["store"] is False
    assert sent["tools"] == [SEARCH_TOOL]
    assert sent["tool_choice"] == "auto"
    assert sent["parallel_tool_calls"] is False
    assert sent["temperature"] == 0.0
    assert sent["reasoning"] == {"effort": "none"}
    assert sent["include"] == ["reasoning.encrypted_content"]
    assert sent["timeout"] == 20
    assert "text_format" not in sent

    assert turn.text == "Tôi sẽ tìm sản phẩm."
    assert [(c.call_id, c.name, c.arguments) for c in turn.calls] == [
        ("call_abc", "search_products", '{"query": "bình giữ nhiệt"}')
    ]
    # Every output item comes back, in order, ready to be replayed (store=False, D107).
    assert [item["type"] for item in turn.output_items] == ["reasoning", "message", "function_call"]
    assert turn.output_items[0]["encrypted_content"] == "opaque"
    assert turn.output_items[2]["call_id"] == "call_abc"
    assert turn.model == "test-model-2026-03-17"
    assert (turn.input_tokens, turn.output_tokens, turn.reasoning_tokens) == (900, 40, 0)
    row = (await db.execute(select(LLMCall))).scalar_one()
    assert (row.purpose, row.ok, row.input_tokens, row.output_tokens) == ("agent", True, 900, 40)
    assert row.cost_micro_usd == turn.cost_micro_usd == round(900 * 0.15 + 40 * 0.6)


async def test_call_tools_omits_unset_options(db: AsyncSession) -> None:
    sdk = _FakeToolSDK(_sdk_response([MESSAGE_ITEM]))
    turn = await OpenAILLMClient(sdk_client=sdk).call_tools(**tool_kwargs(tool_choice="none"))
    assert sdk.kwargs["tool_choice"] == "none"
    for key in ("temperature", "reasoning", "include", "max_output_tokens"):
        assert key not in sdk.kwargs
    assert turn.calls == ()
    assert turn.text == "Tôi sẽ tìm sản phẩm."


async def test_call_tools_incomplete_response_is_schema_error(db: AsyncSession) -> None:
    sdk = _FakeToolSDK(_sdk_response([], status="incomplete"))
    with pytest.raises(LLMSchemaError):
        await OpenAILLMClient(sdk_client=sdk).call_tools(**tool_kwargs())
    row = (await db.execute(select(LLMCall))).scalar_one()
    assert (row.ok, row.input_tokens) == (False, 900)


def _rate_limit(code: str) -> openai.RateLimitError:
    body = {"message": "limit", "type": code, "param": None, "code": code}
    return openai.RateLimitError("limit", response=httpx.Response(429, request=_REQUEST), body=body)


@pytest.mark.parametrize(
    ("sdk_error", "expected"),
    [
        (_rate_limit("insufficient_quota"), LLMQuotaExceededError),
        (_rate_limit("rate_limit_exceeded"), LLMUnavailableError),
        (openai.APITimeoutError(request=_REQUEST), LLMTimeoutError),
        (_status_error(openai.InternalServerError, 503), LLMUnavailableError),
    ],
    ids=["insufficient-quota", "rate-limit-exceeded", "timeout", "5xx"],
)
async def test_call_tools_errors_are_mapped(
    db: AsyncSession, sdk_error: Exception, expected: type[Exception]
) -> None:
    client = OpenAILLMClient(sdk_client=_FakeToolSDK(sdk_error))
    with pytest.raises(expected) as info:
        await client.call_tools(**tool_kwargs())
    if expected is LLMUnavailableError:
        assert not isinstance(info.value, LLMQuotaExceededError)
    row = (await db.execute(select(LLMCall))).scalar_one()
    assert (row.purpose, row.ok) == ("agent", False)


async def test_parse_maps_insufficient_quota(db: AsyncSession) -> None:
    client = OpenAILLMClient(sdk_client=_FakeSDK(_rate_limit("insufficient_quota")))
    with pytest.raises(LLMQuotaExceededError):
        await client.parse(**call_kwargs())


async def test_parse_sends_reasoning_effort(db: AsyncSession) -> None:
    sdk = _FakeSDK(_FakeResponse(Verdict(ok=True)))
    await OpenAILLMClient(sdk_client=sdk).parse(**call_kwargs(reasoning_effort="none"))
    assert sdk.responses.kwargs["reasoning"] == {"effort": "none"}


async def test_mock_tool_turns_build_replayable_items(db: AsyncSession) -> None:
    client = MockLLMClient(
        [
            MockToolTurn(
                text="Đang tìm.",
                calls=(MockToolCall("search_products", {"query": "ấm đun"}),),
            ),
            LLMQuotaExceededError("no credit"),
        ]
    )
    turn = await client.call_tools(**tool_kwargs())
    assert turn.text == "Đang tìm."
    assert turn.calls[0].name == "search_products"
    assert turn.calls[0].arguments == '{"query": "ấm đun"}'
    assert [i["type"] for i in turn.output_items] == ["message", "function_call"]
    assert client.calls[0]["kind"] == "call_tools"

    with pytest.raises(LLMQuotaExceededError):
        await client.call_tools(**tool_kwargs())
    rows = (await db.execute(select(LLMCall).order_by(LLMCall.id))).scalars().all()
    assert [r.ok for r in rows] == [True, False]


async def test_missing_model_rejects_tool_call(db: AsyncSession) -> None:
    client = MockLLMClient([MockToolTurn(text="x")])
    with pytest.raises(LLMNotConfiguredError):
        await client.call_tools(**tool_kwargs(model=""))
    assert client.calls == []


async def test_retrieve_model_info_reports_shutdown_date() -> None:
    from openai.types import Model

    from app.llm.client import retrieve_model_info

    class _Models:
        async def retrieve(self, model: str) -> Model:
            return Model(
                id=model, created=1, object="model", owned_by="system", shutdown_date="2027-01-14"
            )

    class _SDK:
        models = _Models()

    info = await retrieve_model_info("m-2026-03-17", sdk_client=_SDK())
    assert (info.id, info.shutdown_date) == ("m-2026-03-17", "2027-01-14")


async def test_retrieve_model_info_maps_errors() -> None:
    from app.llm.client import retrieve_model_info

    class _Models:
        async def retrieve(self, model: str) -> Any:
            raise _status_error(openai.NotFoundError, 404)

    class _SDK:
        models = _Models()

    with pytest.raises(LLMUnavailableError):
        await retrieve_model_info("missing", sdk_client=_SDK())


def test_cached_tokens_use_the_cached_price_when_configured() -> None:
    from decimal import Decimal

    from app.config import ModelPrice
    from app.llm.client import compute_cost_micro_usd

    priced = {
        "m": ModelPrice(input=Decimal("0.75"), cached_input=Decimal("0.075"), output=Decimal("4.5"))
    }
    # 1000 input of which 600 cached, 100 output: 400*0.75 + 600*0.075 + 100*4.5 = 795
    assert compute_cost_micro_usd("m", 1000, 100, priced, cached_tokens=600) == 795
    plain = {"m": ModelPrice(input=Decimal("0.75"), output=Decimal("4.5"))}
    assert compute_cost_micro_usd("m", 1000, 100, plain, cached_tokens=600) == 1200
    assert compute_cost_micro_usd("m", 1000, 100, priced, cached_tokens=5000) == 75 + 450


def test_refused_requests_map_to_a_non_retryable_error() -> None:
    from app.llm.client import LLMRequestError, _map_sdk_error

    bad = _map_sdk_error(_status_error(openai.BadRequestError, 400)).error
    assert isinstance(bad, LLMRequestError) and isinstance(bad, LLMUnavailableError)
    server = _map_sdk_error(_status_error(openai.InternalServerError, 500)).error
    assert type(server) is LLMUnavailableError
