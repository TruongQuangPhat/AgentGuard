"""The AI judge (SPEC §9.3): types, the `Judge` interface and the P3 stub.

The judge reads the payment request and what the agent read, and answers three questions:
does the order match the user's intent, does the content contain a prompt injection, and is
anything wrong with the shop or the payee. It never sees the protection level; thresholds
are applied in code (`app.guard.decision`). It has no tools and can only make a decision
stricter (CLAUDE.md invariant 3).

P3 uses `StubJudge` (always low risk, no LLM call, decision 1 of `docs/plans/P3.md`); P4 adds
the LLM judge to this module behind the same interface.
"""

from dataclasses import dataclass, field
from typing import Protocol

from pydantic import BaseModel, ConfigDict

from app.schemas.common import IntentItem, ObservedBlock


class InjectionEvidence(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ref: str
    quote: str  # verbatim quote, at most 200 characters after post-processing


class JudgeResult(BaseModel):
    """Structured output of the judge. Display fields are Vietnamese (SPEC §16)."""

    model_config = ConfigDict(extra="forbid")

    intent_match: bool
    intent_mismatch_details: list[str]
    injection_detected: bool
    injection_evidence: list[InjectionEvidence]
    merchant_concerns: list[str]
    risk_score: float
    reasons: list[str]
    user_message: str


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
