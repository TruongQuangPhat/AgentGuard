"""The only gateway to OpenAI (SPEC §4 rule 7, CLAUDE.md invariant 8).

- This is the only module that imports `openai` and reads `OPENAI_API_KEY`.
- `parse()` uses the Responses API with structured outputs validated by a Pydantic schema
  (judge, parser). `call_tools()` runs one function-calling turn for the shopping agent; the
  caller validates the tool arguments with Pydantic (`app/agent/tools.py`).
- With `store=False` nothing is kept server-side: `call_tools()` returns every output item so
  the caller can send the whole conversation back, and callers of reasoning models ask for
  `reasoning.encrypted_content` so reasoning items can be replayed (D107).
- Every call (successful or not) is logged and stored in `llm_calls` with its cost in
  integer micro-USD, which feeds DAILY_USD_CAP and target Q8.
- Errors are mapped to `LLMError` subclasses so callers can fail closed (judge → ASK).
- Retries are the caller's job (D042, D110), so the SDK's built-in retries are disabled.
  A 429 `insufficient_quota` is `LLMQuotaExceededError`, which no caller retries; a 429
  `rate_limit_exceeded` is a transient `LLMUnavailableError`.

`MockLLMClient` is the test double: unit and integration tests never call a real LLM.
"""

import json
import logging
import time
from abc import ABC, abstractmethod
from collections import deque
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from typing import Any, Literal
from uuid import UUID

import openai
from pydantic import BaseModel, ConfigDict, SecretStr, ValidationError
from pydantic_settings import BaseSettings, SettingsConfigDict

from app.config import ModelPrice, get_settings
from app.db import get_sessionmaker
from app.enums import LLMPurpose
from app.models import LLMCall

logger = logging.getLogger("app.llm")


class LLMError(Exception):
    """Base class: any failure of an LLM call. Callers fail closed on it."""


class LLMTimeoutError(LLMError):
    """The call exceeded its timeout. Not retried (D042)."""


class LLMUnavailableError(LLMError):
    """Network error, rate limit, 5xx or other API error."""


class LLMRequestError(LLMUnavailableError):
    """HTTP 4xx other than 408/409/429: the request itself was refused (bad parameter...).
    Retrying cannot help; the judge never retries it. Subclass of `LLMUnavailableError` so the
    agent's existing handling (D110) is unchanged."""


class LLMQuotaExceededError(LLMError):
    """429 `insufficient_quota`: the account has no credit left. Never retried (D110)."""


class LLMSchemaError(LLMError):
    """The model output did not match the requested schema (or was refused/truncated)."""


class LLMNotConfiguredError(LLMError):
    """API key or model name missing."""


@dataclass(frozen=True)
class LLMResult[T: BaseModel]:
    parsed: T
    model: str
    input_tokens: int
    output_tokens: int
    latency_ms: int
    cost_micro_usd: int
    cached_tokens: int = 0  # part of input_tokens served from the prompt cache


class ToolCall(BaseModel):
    """One function call requested by the model. `arguments` is the raw JSON string; the
    caller validates it against the tool's Pydantic schema."""

    model_config = ConfigDict(frozen=True)

    call_id: str
    name: str
    arguments: str


@dataclass(frozen=True)
class ToolTurn:
    """One function-calling turn of the agent."""

    text: str
    calls: tuple[ToolCall, ...]
    # Every output item (messages, function calls, reasoning) as JSON-ready dicts, to append
    # to the next request's input unchanged (store=False keeps no server-side state).
    output_items: tuple[dict[str, Any], ...]
    model: str
    input_tokens: int
    output_tokens: int
    reasoning_tokens: int
    latency_ms: int
    cost_micro_usd: int
    cached_tokens: int = 0


@dataclass(frozen=True)
class _RawResult:
    parsed: BaseModel
    model: str
    input_tokens: int
    output_tokens: int
    cached_tokens: int = 0


@dataclass(frozen=True)
class _RawToolTurn:
    text: str
    calls: tuple[ToolCall, ...]
    output_items: tuple[dict[str, Any], ...]
    model: str
    input_tokens: int
    output_tokens: int
    reasoning_tokens: int = 0
    cached_tokens: int = 0


ToolChoice = Literal["auto", "none", "required"]


class _UsageError(Exception):
    """Internal carrier: an LLMError plus the tokens already consumed, if known."""

    def __init__(self, error: LLMError, input_tokens: int = 0, output_tokens: int = 0) -> None:
        super().__init__(str(error))
        self.error = error
        self.input_tokens = input_tokens
        self.output_tokens = output_tokens


def compute_cost_micro_usd(
    model: str,
    input_tokens: int,
    output_tokens: int,
    prices: dict[str, ModelPrice],
    cached_tokens: int = 0,
) -> int:
    """Cost in integer micro-USD. Prices are USD per 1M tokens, so 1 token x price = micro-USD.

    `cached_tokens` (part of `input_tokens`) are charged at `cached_input` when the price has
    one, else at the full input price (D125). An unknown model is charged at the highest
    configured price, so the daily cap can only over-count, never under-count.
    """
    price = prices.get(model)
    if price is None:
        if not prices:
            logger.warning("No MODEL_PRICES_JSON configured; cost of %s recorded as 0", model)
            return 0
        logger.warning("No price for model %s; using the highest configured price", model)
        price = ModelPrice(
            input=max(p.input for p in prices.values()),
            output=max(p.output for p in prices.values()),
        )
    cached = min(max(cached_tokens, 0), input_tokens)
    cached_price = price.input if price.cached_input is None else price.cached_input
    cost = (
        Decimal(input_tokens - cached) * price.input
        + Decimal(cached) * cached_price
        + Decimal(output_tokens) * price.output
    )
    return int(cost.quantize(Decimal(1), rounding=ROUND_HALF_UP))


class BaseLLMClient(ABC):
    """Shared accounting: timing, cost, logging and the `llm_calls` row."""

    async def parse[T: BaseModel](
        self,
        *,
        purpose: LLMPurpose,
        model: str,
        instructions: str,
        input: str | Sequence[dict[str, Any]],
        schema: type[T],
        timeout_s: float,
        max_output_tokens: int | None = None,
        temperature: float | None = None,
        reasoning_effort: str | None = None,
        prompt_cache_key: str | None = None,
        session_id: UUID | None = None,
        run_id: UUID | None = None,
    ) -> LLMResult[T]:
        raw, latency_ms, cost = await self._accounted(
            purpose,
            model,
            session_id,
            run_id,
            lambda: self._parse(
                model=model,
                instructions=instructions,
                input=input,
                schema=schema,
                timeout_s=timeout_s,
                max_output_tokens=max_output_tokens,
                temperature=temperature,
                reasoning_effort=reasoning_effort,
                prompt_cache_key=prompt_cache_key,
            ),
        )
        if not isinstance(raw.parsed, schema):
            raise LLMSchemaError(f"Expected {schema.__name__}, got {type(raw.parsed).__name__}")
        return LLMResult(
            parsed=raw.parsed,
            model=raw.model,
            input_tokens=raw.input_tokens,
            output_tokens=raw.output_tokens,
            latency_ms=latency_ms,
            cost_micro_usd=cost,
            cached_tokens=raw.cached_tokens,
        )

    async def call_tools(
        self,
        *,
        purpose: LLMPurpose,
        model: str,
        instructions: str,
        input: Sequence[dict[str, Any]],
        tools: Sequence[dict[str, Any]],
        timeout_s: float,
        tool_choice: ToolChoice = "auto",
        parallel_tool_calls: bool = False,
        temperature: float | None = None,
        reasoning_effort: str | None = None,
        include: Sequence[str] | None = None,
        max_output_tokens: int | None = None,
        session_id: UUID | None = None,
        run_id: UUID | None = None,
    ) -> ToolTurn:
        """One function-calling turn: the model answers with text, tool calls, or both."""
        raw, latency_ms, cost = await self._accounted(
            purpose,
            model,
            session_id,
            run_id,
            lambda: self._call_tools(
                model=model,
                instructions=instructions,
                input=input,
                tools=tools,
                timeout_s=timeout_s,
                tool_choice=tool_choice,
                parallel_tool_calls=parallel_tool_calls,
                temperature=temperature,
                reasoning_effort=reasoning_effort,
                include=include,
                max_output_tokens=max_output_tokens,
            ),
        )
        return ToolTurn(
            text=raw.text,
            calls=raw.calls,
            output_items=raw.output_items,
            model=raw.model,
            input_tokens=raw.input_tokens,
            output_tokens=raw.output_tokens,
            reasoning_tokens=raw.reasoning_tokens,
            latency_ms=latency_ms,
            cost_micro_usd=cost,
            cached_tokens=raw.cached_tokens,
        )

    async def _accounted[R: (
        _RawResult,
        _RawToolTurn,
    )](
        self,
        purpose: LLMPurpose,
        model: str,
        session_id: UUID | None,
        run_id: UUID | None,
        call: Callable[[], Awaitable[R]],
    ) -> tuple[R, int, int]:
        """Run one call and record it (also when it fails). Returns (raw, latency_ms, cost)."""
        if not model:
            raise LLMNotConfiguredError(f"No model configured for purpose {purpose.value}")

        started = time.perf_counter()
        try:
            raw = await call()
        except _UsageError as failure:
            await self._record(
                purpose,
                model,
                failure.input_tokens,
                failure.output_tokens,
                _elapsed_ms(started),
                ok=False,
                session_id=session_id,
                run_id=run_id,
            )
            raise failure.error from failure

        latency_ms = _elapsed_ms(started)
        cost = await self._record(
            purpose,
            model,
            raw.input_tokens,
            raw.output_tokens,
            latency_ms,
            ok=True,
            session_id=session_id,
            run_id=run_id,
            served_model=raw.model,
            cached_tokens=raw.cached_tokens,
        )
        return raw, latency_ms, cost

    @abstractmethod
    async def _parse(
        self,
        *,
        model: str,
        instructions: str,
        input: str | Sequence[dict[str, Any]],
        schema: type[BaseModel],
        timeout_s: float,
        max_output_tokens: int | None,
        temperature: float | None,
        reasoning_effort: str | None,
        prompt_cache_key: str | None = None,
    ) -> _RawResult:
        """Perform the call. Raise `_UsageError` wrapping an `LLMError` on failure."""

    @abstractmethod
    async def _call_tools(
        self,
        *,
        model: str,
        instructions: str,
        input: Sequence[dict[str, Any]],
        tools: Sequence[dict[str, Any]],
        timeout_s: float,
        tool_choice: ToolChoice,
        parallel_tool_calls: bool,
        temperature: float | None,
        reasoning_effort: str | None,
        include: Sequence[str] | None,
        max_output_tokens: int | None,
    ) -> _RawToolTurn:
        """Perform the call. Raise `_UsageError` wrapping an `LLMError` on failure."""

    async def _record(
        self,
        purpose: LLMPurpose,
        model: str,
        input_tokens: int,
        output_tokens: int,
        latency_ms: int,
        *,
        ok: bool,
        session_id: UUID | None,
        run_id: UUID | None,
        served_model: str | None = None,
        cached_tokens: int = 0,
    ) -> int:
        """Price by the requested model name (the MODEL_PRICES_JSON key); store the model the
        API actually served, which can differ when an alias is used."""
        cost = compute_cost_micro_usd(
            model,
            input_tokens,
            output_tokens,
            get_settings().model_prices_json,
            cached_tokens=cached_tokens,
        )
        model = served_model or model
        logger.info(
            "llm_call purpose=%s model=%s input_tokens=%d cached_tokens=%d output_tokens=%d "
            "latency_ms=%d cost_micro_usd=%d ok=%s",
            purpose.value,
            model,
            input_tokens,
            cached_tokens,
            output_tokens,
            latency_ms,
            cost,
            ok,
        )
        try:
            async with get_sessionmaker()() as db:
                db.add(
                    LLMCall(
                        session_id=session_id,
                        run_id=run_id,
                        purpose=purpose.value,
                        model=model,
                        input_tokens=input_tokens,
                        output_tokens=output_tokens,
                        cost_micro_usd=cost,
                        latency_ms=latency_ms,
                        ok=ok,
                    )
                )
                await db.commit()
        except Exception:
            # Never break the caller because accounting failed, but make it visible.
            logger.exception("Failed to record llm_calls row (purpose=%s)", purpose.value)
        return cost


def _elapsed_ms(started: float) -> int:
    return int((time.perf_counter() - started) * 1000)


class _OpenAISettings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", case_sensitive=False)

    openai_api_key: SecretStr | None = None


def _usage_tokens(response: Any) -> tuple[int, int]:
    usage = getattr(response, "usage", None)
    if usage is None:
        return 0, 0
    return int(usage.input_tokens or 0), int(usage.output_tokens or 0)


def _cached_tokens(response: Any) -> int:
    details = getattr(getattr(response, "usage", None), "input_tokens_details", None)
    return int(getattr(details, "cached_tokens", 0) or 0)


def _reasoning_tokens(response: Any) -> int:
    details = getattr(getattr(response, "usage", None), "output_tokens_details", None)
    return int(getattr(details, "reasoning_tokens", 0) or 0)


QUOTA_ERROR_CODE = "insufficient_quota"


def _is_quota_error(exc: openai.APIStatusError) -> bool:
    """429 `insufficient_quota` (no credit) as opposed to `rate_limit_exceeded` (transient)."""
    return exc.status_code == 429 and QUOTA_ERROR_CODE in (
        getattr(exc, "code", None),
        getattr(exc, "type", None),
    )


def _map_sdk_error(exc: Exception) -> _UsageError:
    if isinstance(exc, openai.APITimeoutError):
        return _UsageError(LLMTimeoutError(str(exc)))
    if isinstance(exc, (openai.LengthFinishReasonError, openai.ContentFilterFinishReasonError)):
        return _UsageError(LLMSchemaError(type(exc).__name__))
    if isinstance(exc, ValidationError):
        return _UsageError(LLMSchemaError("Output failed schema validation"))
    if isinstance(exc, openai.APIStatusError):
        if _is_quota_error(exc):
            return _UsageError(LLMQuotaExceededError("HTTP 429 insufficient_quota"))
        param = getattr(exc, "param", None)
        detail = f" param={param}" if param else ""
        if 400 <= exc.status_code < 500 and exc.status_code not in (408, 409, 429):
            return _UsageError(LLMRequestError(f"HTTP {exc.status_code}{detail}"))
        return _UsageError(LLMUnavailableError(f"HTTP {exc.status_code}{detail}"))
    # Connection errors and any other SDK error.
    return _UsageError(LLMUnavailableError(type(exc).__name__))


def _common_kwargs(
    *,
    model: str,
    instructions: str,
    input: Any,
    timeout_s: float,
    max_output_tokens: int | None,
    temperature: float | None,
    reasoning_effort: str | None,
) -> dict[str, Any]:
    kwargs: dict[str, Any] = {
        "model": model,
        "instructions": instructions,
        "input": input,
        "timeout": timeout_s,
        "store": False,
    }
    if max_output_tokens is not None:
        kwargs["max_output_tokens"] = max_output_tokens
    if temperature is not None:
        kwargs["temperature"] = temperature
    if reasoning_effort is not None:
        kwargs["reasoning"] = {"effort": reasoning_effort}
    return kwargs


def _dump_output_item(item: Any) -> dict[str, Any]:
    """An output item as the dict the API sent, ready to be sent back as input."""
    if isinstance(item, dict):
        return dict(item)
    return dict(item.model_dump(mode="json", exclude_unset=True, by_alias=True))


@dataclass(frozen=True)
class ModelInfo:
    """What `GET /v1/models/{model}` says about a model (pre-flight check, D107)."""

    id: str
    owned_by: str
    created: int
    shutdown_date: str | None


async def retrieve_model_info(model: str, sdk_client: Any | None = None) -> ModelInfo:
    """Look a model up in the OpenAI model list. Raises `LLMError` subclasses."""
    client = OpenAILLMClient(sdk_client=sdk_client)
    try:
        model_obj = await client._client().models.retrieve(model)
    except _UsageError as failure:
        raise failure.error from failure
    except openai.OpenAIError as exc:
        raise _map_sdk_error(exc).error from exc
    shutdown = getattr(model_obj, "shutdown_date", None)
    return ModelInfo(
        id=str(model_obj.id),
        owned_by=str(getattr(model_obj, "owned_by", "") or ""),
        created=int(getattr(model_obj, "created", 0) or 0),
        shutdown_date=str(shutdown) if shutdown else None,
    )


class OpenAILLMClient(BaseLLMClient):
    """Real client using the OpenAI Responses API."""

    def __init__(self, sdk_client: Any | None = None) -> None:
        self._sdk_client = sdk_client

    def _client(self) -> Any:
        if self._sdk_client is None:
            api_key = _OpenAISettings().openai_api_key
            if api_key is None or not api_key.get_secret_value():
                raise _UsageError(LLMNotConfiguredError("OPENAI_API_KEY is not set"))
            self._sdk_client = openai.AsyncOpenAI(api_key=api_key.get_secret_value(), max_retries=0)
        return self._sdk_client

    async def _parse(
        self,
        *,
        model: str,
        instructions: str,
        input: str | Sequence[dict[str, Any]],
        schema: type[BaseModel],
        timeout_s: float,
        max_output_tokens: int | None,
        temperature: float | None,
        reasoning_effort: str | None,
        prompt_cache_key: str | None = None,
    ) -> _RawResult:
        kwargs = _common_kwargs(
            model=model,
            instructions=instructions,
            input=input,
            timeout_s=timeout_s,
            max_output_tokens=max_output_tokens,
            temperature=temperature,
            reasoning_effort=reasoning_effort,
        )
        kwargs["text_format"] = schema
        if prompt_cache_key:
            kwargs["prompt_cache_key"] = prompt_cache_key
        try:
            response = await self._client().responses.parse(**kwargs)
        except _UsageError:
            raise
        except Exception as exc:
            if isinstance(exc, (openai.OpenAIError, ValidationError)):
                raise _map_sdk_error(exc) from exc
            raise

        input_tokens, output_tokens = _usage_tokens(response)
        parsed = getattr(response, "output_parsed", None)
        if parsed is None:
            # Refusal or empty output: tokens were still spent.
            raise _UsageError(LLMSchemaError("No parsed output"), input_tokens, output_tokens)
        return _RawResult(
            parsed=parsed,
            model=str(getattr(response, "model", model) or model),
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            cached_tokens=_cached_tokens(response),
        )

    async def _call_tools(
        self,
        *,
        model: str,
        instructions: str,
        input: Sequence[dict[str, Any]],
        tools: Sequence[dict[str, Any]],
        timeout_s: float,
        tool_choice: ToolChoice,
        parallel_tool_calls: bool,
        temperature: float | None,
        reasoning_effort: str | None,
        include: Sequence[str] | None,
        max_output_tokens: int | None,
    ) -> _RawToolTurn:
        kwargs = _common_kwargs(
            model=model,
            instructions=instructions,
            input=list(input),
            timeout_s=timeout_s,
            max_output_tokens=max_output_tokens,
            temperature=temperature,
            reasoning_effort=reasoning_effort,
        )
        kwargs["tools"] = list(tools)
        kwargs["tool_choice"] = tool_choice
        kwargs["parallel_tool_calls"] = parallel_tool_calls
        if include:
            kwargs["include"] = list(include)
        try:
            response = await self._client().responses.create(**kwargs)
        except _UsageError:
            raise
        except openai.OpenAIError as exc:
            raise _map_sdk_error(exc) from exc

        input_tokens, output_tokens = _usage_tokens(response)
        try:
            output = list(getattr(response, "output", None) or [])
            items = tuple(_dump_output_item(item) for item in output)
            calls = tuple(
                ToolCall(
                    call_id=item["call_id"], name=item["name"], arguments=item.get("arguments", "")
                )
                for item in items
                if item.get("type") == "function_call"
            )
            text = str(getattr(response, "output_text", "") or "")
        except (KeyError, TypeError, ValidationError) as exc:
            raise _UsageError(
                LLMSchemaError("Malformed function-calling output"), input_tokens, output_tokens
            ) from exc
        if getattr(response, "status", "completed") == "incomplete":
            raise _UsageError(LLMSchemaError("Incomplete response"), input_tokens, output_tokens)
        return _RawToolTurn(
            text=text,
            calls=calls,
            output_items=items,
            model=str(getattr(response, "model", model) or model),
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            reasoning_tokens=_reasoning_tokens(response),
            cached_tokens=_cached_tokens(response),
        )


@dataclass(frozen=True)
class MockResponse:
    """A canned structured-output result for `MockLLMClient.parse`."""

    parsed: BaseModel
    input_tokens: int = 100
    output_tokens: int = 50
    cached_tokens: int = 0


@dataclass(frozen=True)
class MockToolCall:
    name: str
    arguments: dict[str, Any] | str


@dataclass(frozen=True)
class MockToolTurn:
    """A canned function-calling turn for `MockLLMClient.call_tools`."""

    text: str = ""
    calls: tuple[MockToolCall, ...] = ()
    input_tokens: int = 100
    output_tokens: int = 50
    reasoning_items: tuple[dict[str, Any], ...] = ()


class MockLLMClient(BaseLLMClient):
    """Test double. Queue `MockResponse`, `MockToolTurn` or `LLMError` instances (each one is
    consumed by one call); inspect `calls`."""

    def __init__(self, responses: Sequence[MockResponse | MockToolTurn | LLMError] = ()) -> None:
        self._queue: deque[MockResponse | MockToolTurn | LLMError] = deque(responses)
        self.calls: list[dict[str, Any]] = []
        self._call_counter = 0

    def enqueue(self, *responses: MockResponse | MockToolTurn | LLMError) -> None:
        self._queue.extend(responses)

    def _next(self) -> MockResponse | MockToolTurn:
        if not self._queue:
            raise _UsageError(LLMUnavailableError("MockLLMClient has no queued response"))
        item = self._queue.popleft()
        if isinstance(item, LLMError):
            raise _UsageError(item)
        return item

    async def _parse(
        self,
        *,
        model: str,
        instructions: str,
        input: str | Sequence[dict[str, Any]],
        schema: type[BaseModel],
        timeout_s: float,
        max_output_tokens: int | None,
        temperature: float | None,
        reasoning_effort: str | None,
        prompt_cache_key: str | None = None,
    ) -> _RawResult:
        self.calls.append(
            {
                "kind": "parse",
                "model": model,
                "instructions": instructions,
                "input": input,
                "schema": schema,
                "timeout_s": timeout_s,
                "max_output_tokens": max_output_tokens,
                "temperature": temperature,
                "reasoning_effort": reasoning_effort,
                "prompt_cache_key": prompt_cache_key,
            }
        )
        item = self._next()
        if not isinstance(item, MockResponse):
            raise _UsageError(LLMSchemaError("MockLLMClient: queued item is not a MockResponse"))
        return _RawResult(
            parsed=item.parsed,
            model=model,
            input_tokens=item.input_tokens,
            output_tokens=item.output_tokens,
            cached_tokens=item.cached_tokens,
        )

    async def _call_tools(
        self,
        *,
        model: str,
        instructions: str,
        input: Sequence[dict[str, Any]],
        tools: Sequence[dict[str, Any]],
        timeout_s: float,
        tool_choice: ToolChoice,
        parallel_tool_calls: bool,
        temperature: float | None,
        reasoning_effort: str | None,
        include: Sequence[str] | None,
        max_output_tokens: int | None,
    ) -> _RawToolTurn:
        self.calls.append(
            {
                "kind": "call_tools",
                "model": model,
                "instructions": instructions,
                # Copy: the caller keeps appending to its conversation list.
                "input": [dict(entry) for entry in input],
                "tools": list(tools),
                "timeout_s": timeout_s,
                "tool_choice": tool_choice,
                "parallel_tool_calls": parallel_tool_calls,
                "temperature": temperature,
                "reasoning_effort": reasoning_effort,
                "include": list(include) if include else None,
                "max_output_tokens": max_output_tokens,
            }
        )
        item = self._next()
        if not isinstance(item, MockToolTurn):
            raise _UsageError(LLMSchemaError("MockLLMClient: queued item is not a MockToolTurn"))

        items: list[dict[str, Any]] = [dict(r) for r in item.reasoning_items]
        if item.text:
            items.append(
                {
                    "type": "message",
                    "role": "assistant",
                    "content": [{"type": "output_text", "text": item.text, "annotations": []}],
                }
            )
        calls: list[ToolCall] = []
        for mock_call in item.calls:
            self._call_counter += 1
            arguments = (
                mock_call.arguments
                if isinstance(mock_call.arguments, str)
                else json.dumps(mock_call.arguments, ensure_ascii=False)
            )
            call = ToolCall(
                call_id=f"call_{self._call_counter}", name=mock_call.name, arguments=arguments
            )
            calls.append(call)
            items.append(
                {
                    "type": "function_call",
                    "call_id": call.call_id,
                    "name": call.name,
                    "arguments": call.arguments,
                }
            )
        return _RawToolTurn(
            text=item.text,
            calls=tuple(calls),
            output_items=tuple(items),
            model=model,
            input_tokens=item.input_tokens,
            output_tokens=item.output_tokens,
        )


_default_client: BaseLLMClient | None = None


def get_llm_client() -> BaseLLMClient:
    """FastAPI dependency / service accessor. Tests override it with `MockLLMClient`."""
    global _default_client
    if _default_client is None:
        _default_client = OpenAILLMClient()
    return _default_client
