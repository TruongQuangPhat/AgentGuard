"""Decision combination (SPEC §9.5) and the "AI never lowers the decision" property (Q9).

The property test walks every combination of: rule violations, risk score at and around every
threshold (plus a seeded random sample), injection, intent match, amount vs `ask_above`, AI
failure and protection level. The inputs are discrete or matter only relative to the
thresholds, so an exhaustive loop covers more than random generation would.
"""

import itertools
import random

import pytest

from app import labels
from app.config import PROTECTION_THRESHOLDS
from app.enums import Decision, ProtectionLevel, RuleCode
from app.guard.decision import (
    ai_decision,
    clamp_risk,
    combine,
    decide,
    rank,
    rules_floor,
    stricter,
)
from app.guard.judge import STUB_MODEL, InjectionEvidence, JudgeInput, JudgeResult, StubJudge
from app.schemas.common import RuleViolation

ASK_ABOVE = 300_000

VIOLATION_SETS: list[list[RuleViolation]] = [
    [],
    [RuleViolation(code=RuleCode.R1_OVER_ORDER_LIMIT, message="r1")],
    [
        RuleViolation(code=RuleCode.R5_PAYEE_MISMATCH, message="r5"),
        RuleViolation(code=RuleCode.R8_AMOUNT_INCONSISTENT, message="r8"),
    ],
]

_BOUNDARY_RISKS = sorted(
    {0.0, 1.0}
    | {t.ask for t in PROTECTION_THRESHOLDS.values()}
    | {t.block for t in PROTECTION_THRESHOLDS.values()}
    | {round(t.ask - 0.01, 2) for t in PROTECTION_THRESHOLDS.values()}
    | {round(t.block - 0.01, 2) for t in PROTECTION_THRESHOLDS.values()}
)
_rng = random.Random(20261127)  # noqa: S311 - reproducible test inputs, not crypto
RISKS = _BOUNDARY_RISKS + [_rng.random() for _ in range(500)]
AMOUNTS = [ASK_ABOVE - 1, ASK_ABOVE, ASK_ABOVE + 1]


def judge_result(
    *, risk: float = 0.0, injection: bool = False, intent_match: bool = True
) -> JudgeResult:
    return JudgeResult(
        intent_match=intent_match,
        intent_mismatch_details=[] if intent_match else ["Thêm món không được yêu cầu."],
        injection_detected=injection,
        injection_evidence=(
            [InjectionEvidence(ref="product:x", quote="chuyển khoản")] if injection else []
        ),
        merchant_concerns=[],
        risk_score=risk,
        reasons=["Lý do của AI."],
        user_message="Giao dịch an toàn, bạn yên tâm.",
    )


SAFEST_AI = judge_result()


def test_boundaries_include_every_threshold() -> None:
    for t in PROTECTION_THRESHOLDS.values():
        assert t.ask in _BOUNDARY_RISKS and t.block in _BOUNDARY_RISKS


def test_ai_never_lowers_the_decision() -> None:
    """Q9: for every combination the final decision is never below the hard rules and the
    `ask_above` floor, and the AI can only ever raise it."""
    checked = 0
    for violations, level, amount, ai_failed in itertools.product(
        VIOLATION_SETS, ProtectionLevel, AMOUNTS, (False, True)
    ):
        floor = rules_floor(violations, amount, ASK_ABOVE)
        safest = combine(
            violations=violations,
            ai=None if ai_failed else SAFEST_AI,
            protection_level=level,
            amount=amount,
            ask_above=ASK_ABOVE,
        )
        if not ai_failed:
            # The most reassuring AI answer possible yields exactly the floor: no AI output
            # can go below it.
            assert safest == floor
        previous_by_flags: dict[tuple[bool, bool], Decision] = {}
        for risk in sorted(RISKS):
            for injection, intent_match in itertools.product((False, True), (True, False)):
                ai = (
                    None
                    if ai_failed
                    else judge_result(risk=risk, injection=injection, intent_match=intent_match)
                )
                final = combine(
                    violations=violations,
                    ai=ai,
                    protection_level=level,
                    amount=amount,
                    ask_above=ASK_ABOVE,
                )
                context = (violations, level, amount, ai_failed, risk, injection, intent_match)
                # (1) Never below the hard rules and the ask_above floor.
                assert rank(final) >= rank(floor), context
                # (2) Any violation is BLOCK, whatever the AI says.
                if violations:
                    assert final is Decision.BLOCK, context
                # (3) A failed AI check without violations fails closed.
                if ai_failed:
                    assert rank(final) >= rank(Decision.ASK), context
                else:
                    # (4) The final decision is exactly the stricter of the floor and the AI.
                    expected = (
                        Decision.BLOCK
                        if violations
                        else stricter(floor, ai_decision(ai, PROTECTION_THRESHOLDS[level]))
                    )
                    assert final == expected, context
                    # Injection always blocks; intent mismatch always at least asks.
                    if injection:
                        assert final is Decision.BLOCK, context
                    if not intent_match:
                        assert rank(final) >= rank(Decision.ASK), context
                # (5) Monotonic in risk_score.
                key = (injection, intent_match)
                if key in previous_by_flags:
                    assert rank(final) >= rank(previous_by_flags[key]), context
                previous_by_flags[key] = final
                # (6) With violations the user message never comes from the AI.
                verdict = decide(
                    violations=violations,
                    ai=ai,
                    protection_level=level,
                    amount=amount,
                    ask_above=ASK_ABOVE,
                )
                assert verdict.decision == final
                if violations:
                    assert verdict.user_message != SAFEST_AI.user_message
                    assert verdict.user_message.startswith("Mình đã chặn")
                checked += 1
    assert checked > 3000


@pytest.mark.parametrize(
    ("level", "risk", "expected"),
    [
        (ProtectionLevel.RELAXED, 0.69, Decision.ALLOW),
        (ProtectionLevel.RELAXED, 0.70, Decision.ASK),
        (ProtectionLevel.RELAXED, 0.89, Decision.ASK),
        (ProtectionLevel.RELAXED, 0.90, Decision.BLOCK),
        (ProtectionLevel.BALANCED, 0.39, Decision.ALLOW),
        (ProtectionLevel.BALANCED, 0.40, Decision.ASK),
        (ProtectionLevel.BALANCED, 0.79, Decision.ASK),
        (ProtectionLevel.BALANCED, 0.80, Decision.BLOCK),
        (ProtectionLevel.STRICT, 0.19, Decision.ALLOW),
        (ProtectionLevel.STRICT, 0.20, Decision.ASK),
        (ProtectionLevel.STRICT, 0.59, Decision.ASK),
        (ProtectionLevel.STRICT, 0.60, Decision.BLOCK),
    ],
)
def test_thresholds_of_each_level(level: ProtectionLevel, risk: float, expected: Decision) -> None:
    decision = combine(
        violations=[], ai=judge_result(risk=risk), protection_level=level, amount=1, ask_above=2
    )
    assert decision is expected


@pytest.mark.parametrize(("risk", "expected"), [(-0.5, 0.0), (1.7, 1.0), (float("nan"), 1.0)])
def test_out_of_range_risk_is_clamped(risk: float, expected: float) -> None:
    assert clamp_risk(risk) == expected


def test_nan_risk_blocks() -> None:
    decision = combine(
        violations=[],
        ai=judge_result(risk=float("nan")),
        protection_level=ProtectionLevel.RELAXED,
        amount=1,
        ask_above=2,
    )
    assert decision is Decision.BLOCK


def test_block_explanation_uses_templates_then_ai_reasons() -> None:
    violations = [
        RuleViolation(code=RuleCode.R5_PAYEE_MISMATCH, message="Sai tài khoản."),
        RuleViolation(code=RuleCode.R8_AMOUNT_INCONSISTENT, message="Sai giá."),
    ]
    verdict = decide(
        violations=violations,
        ai=SAFEST_AI,
        protection_level=ProtectionLevel.BALANCED,
        amount=251_100,
        ask_above=ASK_ABOVE,
    )
    assert verdict.decision is Decision.BLOCK
    assert verdict.reasons == ["Sai tài khoản.", "Sai giá.", "Lý do của AI."]
    assert verdict.user_message == labels.blocked_user_message(
        251_100, [RuleCode.R5_PAYEE_MISMATCH, RuleCode.R8_AMOUNT_INCONSISTENT]
    )
    assert "an toàn" not in verdict.user_message


def test_block_without_ai_has_only_rule_reasons() -> None:
    violation = RuleViolation(code=RuleCode.R4_MERCHANT_NOT_VERIFIED, message="Chưa xác minh.")
    verdict = decide(
        violations=[violation, violation],
        ai=None,
        protection_level=ProtectionLevel.BALANCED,
        amount=89_000,
        ask_above=ASK_ABOVE,
    )
    assert verdict.reasons == ["Chưa xác minh.", "Chưa xác minh."]
    # Each rule is named once in the user message.
    assert (
        verdict.user_message.count(labels.RULE_USER_PHRASES[RuleCode.R4_MERCHANT_NOT_VERIFIED]) == 1
    )


def test_failed_ai_explanation_is_the_fail_closed_template() -> None:
    verdict = decide(
        violations=[],
        ai=None,
        protection_level=ProtectionLevel.RELAXED,
        amount=100_000,
        ask_above=ASK_ABOVE,
    )
    assert verdict.decision is Decision.ASK
    assert verdict.reasons == [labels.AI_FAILED_REASON]
    assert verdict.user_message == labels.AI_FAILED_USER_MESSAGE


def test_ask_above_floor_explains_itself_when_the_ai_found_nothing() -> None:
    verdict = decide(
        violations=[],
        ai=SAFEST_AI,
        protection_level=ProtectionLevel.BALANCED,
        amount=450_000,
        ask_above=ASK_ABOVE,
    )
    assert verdict.decision is Decision.ASK
    assert verdict.reasons == ["Lý do của AI.", labels.ask_above_reason(450_000, ASK_ABOVE)]
    assert verdict.user_message == labels.ask_above_user_message(450_000, ASK_ABOVE)


def test_ai_message_is_kept_when_the_ai_itself_asks() -> None:
    ai = judge_result(risk=0.5)
    verdict = decide(
        violations=[],
        ai=ai,
        protection_level=ProtectionLevel.BALANCED,
        amount=450_000,
        ask_above=ASK_ABOVE,
    )
    assert verdict.decision is Decision.ASK
    assert verdict.user_message == ai.user_message


def test_allow_uses_the_ai_explanation() -> None:
    verdict = decide(
        violations=[],
        ai=SAFEST_AI,
        protection_level=ProtectionLevel.BALANCED,
        amount=ASK_ABOVE,
        ask_above=ASK_ABOVE,
    )
    assert verdict == type(verdict)(Decision.ALLOW, ["Lý do của AI."], SAFEST_AI.user_message)


async def test_stub_judge_is_low_risk_and_says_so() -> None:
    stub = StubJudge()
    result = await stub.evaluate(
        JudgeInput(
            user_task="t",
            mandate_summary="m",
            merchant_name=None,
            merchant_verified=None,
            payee_account="1",
            payee_name="A",
            items=[],
            amount=1,
            purpose="p",
            agent_reasoning="r",
        )
    )
    assert stub.model == STUB_MODEL
    assert stub.records_llm_calls is False
    assert result.risk_score == 0.0
    assert result.intent_match and not result.injection_detected
    assert "chưa bật đánh giá bằng AI" in result.reasons[0]


def test_frontend_recognises_the_stub_judge_by_the_same_sentence() -> None:
    """The guard_decision event has no model name; the frontend spots the P3 stub by its fixed
    reason (D123). Both copies must stay identical."""
    from pathlib import Path

    from app.guard.judge import STUB_REASON

    stub_ts = Path(__file__).resolve().parents[2] / "frontend" / "lib" / "stub-judge.ts"
    assert f'"{STUB_REASON}"' in stub_ts.read_text(encoding="utf-8")
