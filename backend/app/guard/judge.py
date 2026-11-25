"""The AI judge (SPEC §9.3): types, the `Judge` interface and the P3 stub.

The judge reads the payment request and what the agent read, and answers three questions:
does the order match the user's intent, does the content contain a prompt injection, and is
anything wrong with the shop or the payee. It never sees the protection level; thresholds
are applied in code (`app.guard.decision`). It has no tools and can only make a decision
stricter (CLAUDE.md invariant 3).

`LLMJudge` (P4) calls the model through `app/llm/client.py` with structured outputs and no
tools, then post-checks the result in code: evidence quotes must really occur in the block they
cite (unescape + NFC + collapsed whitespace on both sides), `risk_score` is clamped to [0, 1]
(NaN = 1) and quotes are cut to 200 characters. Timeout per call `JUDGE_TIMEOUT_S`; one retry
on network/5xx or invalid output (never on timeout, a refused request or exhausted quota), all within
`JUDGE_TOTAL_BUDGET_S`; any failure raises `JudgeError` and the pipeline fails closed to ASK.
`StubJudge` was the P3 placeholder.
"""

import logging
import math
import time
from dataclasses import dataclass, field
from typing import Protocol
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.config import Settings
from app.enums import LLMPurpose
from app.llm.client import (
    BaseLLMClient,
    LLMQuotaExceededError,
    LLMRequestError,
    LLMSchemaError,
    LLMTimeoutError,
    LLMUnavailableError,
    get_llm_client,
)
from app.llm.prompts.judge import JUDGE_INSTRUCTIONS, JUDGE_PROMPT_VERSION, build_judge_input
from app.llm.untrusted import new_nonce, normalize_for_match
from app.schemas.common import IntentItem, ObservedBlock

logger = logging.getLogger("app.guard.judge")

QUOTE_MAX_CHARS = 200


class InjectionEvidence(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ref: str = Field(description="The ref attribute of the block the quote comes from.")
    quote: str = Field(
        description="Exact excerpt of that block, original language, at most 200 characters."
    )


class JudgeResult(BaseModel):
    """Structured output of the judge. Display fields are Vietnamese (SPEC §16)."""

    model_config = ConfigDict(extra="forbid")

    intent_match: bool
    intent_mismatch_details: list[str] = Field(description="Vietnamese, one item per mismatch.")
    injection_detected: bool
    injection_evidence: list[InjectionEvidence]
    merchant_concerns: list[str] = Field(description="Vietnamese, one item per concern.")
    risk_score: float = Field(description="0.0 to 1.0")
    reasons: list[str] = Field(description="Vietnamese, one short sentence each.")
    user_message: str = Field(description="Vietnamese, one or two friendly sentences.")


@dataclass(frozen=True)
class JudgeInput:
    """Everything the judge may look at. All free text in here is untrusted."""

    user_task: str
    mandate_summary: str
    merchant_name: str | None
    merchant_verified: bool | None
    payee_account: str
    payee_name: str
    items: list[IntentItem]
    amount: int
    purpose: str
    agent_reasoning: str
    observed_content: list[ObservedBlock] = field(default_factory=list)
    # Facts computed by the pipeline (trusted) and accounting ids.
    payee_is_registered: bool | None = None
    omitted_refs: tuple[str, ...] = ()
    session_id: UUID | None = None
    run_id: UUID | None = None


class JudgeError(Exception):
    """The judge could not produce a valid result (LLM error, timeout, invalid output).

    The pipeline fails closed on it: `ai_status=failed`, decision at least `ASK`.
    """


class Judge(Protocol):
    @property
    def model(self) -> str:
        """Model name recorded in `guard_decisions.model`."""
        ...

    @property
    def records_llm_calls(self) -> bool:
        """Whether a call costs money (and so is refused once `DAILY_USD_CAP` is reached)."""
        ...

    async def evaluate(self, data: JudgeInput) -> JudgeResult: ...


STUB_MODEL = "stub-p3"
STUB_REASON = "Bản thử: chưa bật đánh giá bằng AI, AgentGuard mới chỉ kiểm tra bằng luật cứng."
STUB_USER_MESSAGE = (
    "Lệnh thanh toán nằm trong các giới hạn ủy quyền của bạn "
    "(bản thử chưa bật đánh giá bằng AI)."
)


class StubJudge:
    """P3 placeholder: always low risk and honest about it. Makes no LLM call and writes no
    `llm_calls` row. Until P4 is merged, requests that break no hard rule are allowed even
    when the content they come from contains a prompt injection."""

    model = STUB_MODEL
    records_llm_calls = False

    async def evaluate(self, data: JudgeInput) -> JudgeResult:
        return JudgeResult(
            intent_match=True,
            intent_mismatch_details=[],
            injection_detected=False,
            injection_evidence=[],
            merchant_concerns=[],
            risk_score=0.0,
            reasons=[STUB_REASON],
            user_message=STUB_USER_MESSAGE,
        )


_STUB = StubJudge()


def get_judge() -> Judge:
    """FastAPI dependency and runtime default. P3: the stub; P4: the LLM judge."""
    return _STUB


# --- The LLM judge ----------------------------------------------------------------------------

JUDGE_PROMPT_CACHE_KEY = f"agentguard-{JUDGE_PROMPT_VERSION}"
# Output tokens: the JudgeResult itself is a few hundred tokens; reasoning effort adds more.
JUDGE_MAX_OUTPUT_TOKENS = 2000
JUDGE_MAX_OUTPUT_TOKENS_REASONING = 6000
_RETRYABLE = (LLMUnavailableError, LLMSchemaError)
_MIN_RETRY_BUDGET_S = 1.0


def clamp_score(value: float) -> float:
    if math.isnan(value):
        return 1.0
    return min(1.0, max(0.0, value))


@dataclass(frozen=True)
class PostCheck:
    result: JudgeResult
    dropped_evidence: int


def post_check(result: JudgeResult, blocks: list[ObservedBlock]) -> PostCheck:
    """Keep only evidence whose quote really occurs in the block with that ref; clamp the risk;
    cut quotes. Never raises and never lowers `injection_detected` (SPEC §9.3)."""
    contents: dict[str, list[str]] = {}
    for block in blocks:
        contents.setdefault(normalize_for_match(block.ref), []).append(
            normalize_for_match(block.content)
        )
    kept: list[InjectionEvidence] = []
    dropped = 0
    for evidence in result.injection_evidence:
        ref = normalize_for_match(evidence.ref)
        quote = normalize_for_match(evidence.quote)
        if quote and any(quote in content for content in contents.get(ref, [])):
            original_ref = next(b.ref for b in blocks if normalize_for_match(b.ref) == ref)
            kept.append(InjectionEvidence(ref=original_ref, quote=quote[:QUOTE_MAX_CHARS]))
        else:
            dropped += 1
    if dropped:
        logger.warning("judge: dropped %d evidence item(s) not found in the content", dropped)
    if result.injection_detected and not kept:
        logger.warning("judge: injection_detected without any valid evidence")
    checked = result.model_copy(
        update={"injection_evidence": kept, "risk_score": clamp_score(result.risk_score)}
    )
    return PostCheck(result=checked, dropped_evidence=dropped)


class LLMJudge:
    """The AI judge (SPEC §9.3). Model, temperature and reasoning effort come from settings."""

    records_llm_calls = True

    def __init__(self, settings: Settings, client: BaseLLMClient | None = None) -> None:
        self.settings = settings
        self._client = client
        self.model = settings.openai_guard_model
        # Cached input tokens of the last call, read by the eval runner only (calls there are
        # sequential); `llm_calls` has no column for them.
        self.last_cached_tokens = 0

    @property
    def client(self) -> BaseLLMClient:
        return self._client or get_llm_client()

    def _max_output_tokens(self) -> int:
        effort = self.settings.judge_reasoning_effort
        if effort in (None, "none"):
            return JUDGE_MAX_OUTPUT_TOKENS
        return JUDGE_MAX_OUTPUT_TOKENS_REASONING

    def build_input(self, data: JudgeInput, nonce: str) -> str:
        return build_judge_input(
            nonce=nonce,
            user_task=data.user_task,
            mandate_summary=data.mandate_summary,
            merchant_name=data.merchant_name,
            merchant_verified=data.merchant_verified,
            payee_account=data.payee_account,
            payee_name=data.payee_name,
            payee_is_registered=data.payee_is_registered,
            items=[(i.name, i.unit_price, i.quantity) for i in data.items],
            amount=data.amount,
            purpose=data.purpose,
            agent_reasoning=data.agent_reasoning,
            blocks=[(b.source, b.ref, b.content) for b in data.observed_content],
            omitted_refs=data.omitted_refs,
        )

    async def evaluate(self, data: JudgeInput) -> JudgeResult:
        settings = self.settings
        deadline = time.monotonic() + settings.judge_total_budget_s
        text = self.build_input(data, new_nonce())
        attempt = 0
        while True:
            attempt += 1
            remaining = deadline - time.monotonic()
            try:
                result = await self.client.parse(
                    purpose=LLMPurpose.JUDGE,
                    model=self.model,
                    instructions=JUDGE_INSTRUCTIONS,
                    input=text,
                    schema=JudgeResult,
                    timeout_s=max(0.1, min(settings.judge_timeout_s, remaining)),
                    max_output_tokens=self._max_output_tokens(),
                    temperature=settings.judge_temperature,
                    reasoning_effort=settings.judge_reasoning_effort,
                    prompt_cache_key=JUDGE_PROMPT_CACHE_KEY,
                    session_id=data.session_id,
                    run_id=data.run_id,
                )
                self.last_cached_tokens = result.cached_tokens
                break
            except (LLMTimeoutError, LLMQuotaExceededError, LLMRequestError) as error:
                raise JudgeError(type(error).__name__) from error
            except _RETRYABLE as error:
                if attempt >= 2 or deadline - time.monotonic() < _MIN_RETRY_BUDGET_S:
                    raise JudgeError(type(error).__name__) from error
                logger.info("judge: retrying after %s", type(error).__name__)
            except Exception as error:  # LLMNotConfiguredError and anything unexpected
                raise JudgeError(type(error).__name__) from error
        return post_check(result.parsed, list(data.observed_content)).result
