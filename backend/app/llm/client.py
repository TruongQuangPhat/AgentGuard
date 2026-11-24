"""The only gateway to OpenAI (SPEC §4 rule 7, CLAUDE.md invariant 8).

- This is the only module that imports `openai` and reads `OPENAI_API_KEY`.
- Calls use the Responses API with structured outputs validated by a Pydantic schema.
- Every call (successful or not) is logged and stored in `llm_calls` with its cost in
  integer micro-USD, which feeds DAILY_USD_CAP and target Q8.
- Errors are mapped to `LLMError` subclasses so callers can fail closed (judge → ASK).
- Retries are the caller's job (D042: the judge retries only on network/5xx/schema errors),
  so the SDK's built-in retries are disabled.

`MockLLMClient` is the test double: unit and integration tests never call a real LLM.
"""

import logging
import time
from abc import ABC, abstractmethod
from collections import deque
from collections.abc import Sequence
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from typing import Any
from uuid import UUID

import openai
from pydantic import BaseModel, SecretStr, ValidationError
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


@dataclass(frozen=True)
class _RawResult:
    parsed: BaseModel
    model: str
    input_tokens: int
    output_tokens: int


class _UsageError(Exception):
    """Internal carrier: an LLMError plus the tokens already consumed, if known."""

    def __init__(self, error: LLMError, input_tokens: int = 0, output_tokens: int = 0) -> None:
        super().__init__(str(error))
        self.error = error
        self.input_tokens = input_tokens
        self.output_tokens = output_tokens


def compute_cost_micro_usd(
    model: str, input_tokens: int, output_tokens: int, prices: dict[str, ModelPrice]
) -> int:
    """Cost in integer micro-USD. Prices are USD per 1M tokens, so 1 token x price = micro-USD.

    An unknown model is charged at the highest configured price, so the daily cap can only
    over-count, never under-count.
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
    cost = Decimal(input_tokens) * price.input + Decimal(output_tokens) * price.output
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
        session_id: UUID | None = None,
        run_id: UUID | None = None,
    ) -> LLMResult[T]:
        if not model:
            raise LLMNotConfiguredError(f"No model configured for purpose {purpose.value}")

        started = time.perf_counter()
        try:
            raw = await self._parse(
                model=model,
                instructions=instructions,
                input=input,
                schema=schema,
                timeout_s=timeout_s,
                max_output_tokens=max_output_tokens,
                temperature=temperature,
            )
        except _UsageError as failure:
            latency_ms = _elapsed_ms(started)
            await self._record(
                purpose,
                model,
                failure.input_tokens,
                failure.output_tokens,
                latency_ms,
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
        )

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
    ) -> _RawResult:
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
    ) -> int:
        """Price by the requested model name (the MODEL_PRICES_JSON key); store the model the
        API actually served, which can differ when an alias is used."""
        cost = compute_cost_micro_usd(
            model, input_tokens, output_tokens, get_settings().model_prices_json
        )
        model = served_model or model
        logger.info(
            "llm_call purpose=%s model=%s input_tokens=%d output_tokens=%d latency_ms=%d "
            "cost_micro_usd=%d ok=%s",
            purpose.value,
            model,
            input_tokens,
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


class OpenAILLMClient(BaseLLMClient):
    """Real client using the OpenAI Responses API with structured outputs."""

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
    ) -> _RawResult:
        kwargs: dict[str, Any] = {
            "model": model,
            "instructions": instructions,
            "input": input,
            "text_format": schema,
            "timeout": timeout_s,
            "store": False,
        }
        if max_output_tokens is not None:
            kwargs["max_output_tokens"] = max_output_tokens
        if temperature is not None:
            kwargs["temperature"] = temperature

        try:
            response = await self._client().responses.parse(**kwargs)
        except _UsageError:
            raise
        except openai.APITimeoutError as exc:
            raise _UsageError(LLMTimeoutError(str(exc))) from exc
        except (openai.LengthFinishReasonError, openai.ContentFilterFinishReasonError) as exc:
            raise _UsageError(LLMSchemaError(type(exc).__name__)) from exc
        except ValidationError as exc:
            raise _UsageError(LLMSchemaError("Output failed schema validation")) from exc
        except openai.APIStatusError as exc:
            raise _UsageError(LLMUnavailableError(f"HTTP {exc.status_code}")) from exc
        except openai.OpenAIError as exc:
            # Connection errors and any other SDK error.
            raise _UsageError(LLMUnavailableError(type(exc).__name__)) from exc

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
        )


@dataclass(frozen=True)
class MockResponse:
    """A canned result for `MockLLMClient`."""

    parsed: BaseModel
    input_tokens: int = 100
    output_tokens: int = 50


class MockLLMClient(BaseLLMClient):
    """Test double. Queue `MockResponse` objects or `LLMError` instances; inspect `calls`."""

    def __init__(self, responses: Sequence[MockResponse | LLMError] = ()) -> None:
        self._queue: deque[MockResponse | LLMError] = deque(responses)
        self.calls: list[dict[str, Any]] = []

    def enqueue(self, *responses: MockResponse | LLMError) -> None:
        self._queue.extend(responses)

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
    ) -> _RawResult:
        self.calls.append(
            {
                "model": model,
                "instructions": instructions,
                "input": input,
                "schema": schema,
                "timeout_s": timeout_s,
                "max_output_tokens": max_output_tokens,
                "temperature": temperature,
            }
        )
        if not self._queue:
            raise _UsageError(LLMUnavailableError("MockLLMClient has no queued response"))
        item = self._queue.popleft()
        if isinstance(item, LLMError):
            raise _UsageError(item)
        return _RawResult(
            parsed=item.parsed,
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
