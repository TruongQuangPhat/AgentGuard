"""Combining hard rules, the AI judge and the `ask_above` floor (SPEC §9.2, §9.5).

Pure functions, no I/O. The order of severity is `ALLOW < ASK < BLOCK` and every step can
only raise the decision:

    if rule_violations:          BLOCK          (the AI, if it ran, only explains)
    elif no usable AI result:    ASK            (fail closed: error, timeout, invalid output)
    elif injection_detected:     BLOCK          (every protection level, D004)
    else: thresholds of the level on risk_score; intent mismatch → at least ASK
    amount > ask_above           → at least ASK

The explanation follows SPEC §9.2: with violations, `reasons` are the rule messages followed by
the AI's reasons and `user_message` always comes from a template, so the AI can never say
"safe" next to a block. Without violations they come from the AI; when the AI failed, or when
the `ask_above` floor raised the decision above what the AI found, the template is used.
"""

import math
from collections.abc import Sequence
from dataclasses import dataclass

from app import labels
from app.config import PROTECTION_THRESHOLDS, RiskThresholds
from app.enums import Decision, ProtectionLevel, RuleCode
from app.guard.judge import JudgeResult
from app.schemas.common import RuleViolation

_RANK: dict[Decision, int] = {Decision.ALLOW: 0, Decision.ASK: 1, Decision.BLOCK: 2}


def rank(decision: Decision) -> int:
    return _RANK[decision]


def stricter(a: Decision, b: Decision) -> Decision:
    return a if _RANK[a] >= _RANK[b] else b


def clamp_risk(risk: float) -> float:
    """Keep `risk_score` in [0, 1]. A NaN is treated as the highest risk (fail closed)."""
    if math.isnan(risk):
        return 1.0
    return min(1.0, max(0.0, risk))


def ai_decision(ai: JudgeResult, thresholds: RiskThresholds) -> Decision:
    """What the AI result alone asks for, before the rules and the `ask_above` floor."""
    if ai.injection_detected:
        return Decision.BLOCK
    risk = clamp_risk(ai.risk_score)
    if risk >= thresholds.block:
        decision = Decision.BLOCK
    elif risk >= thresholds.ask:
        decision = Decision.ASK
    else:
        decision = Decision.ALLOW
    if not ai.intent_match:
        decision = stricter(decision, Decision.ASK)
    return decision


def rules_floor(violations: Sequence[RuleViolation], amount: int, ask_above: int) -> Decision:
    """The decision the hard rules and the `ask_above` floor impose, whatever the AI says."""
    if violations:
        return Decision.BLOCK
    if amount > ask_above:
        return Decision.ASK
    return Decision.ALLOW


def combine(
    *,
    violations: Sequence[RuleViolation],
    ai: JudgeResult | None,
    protection_level: ProtectionLevel,
    amount: int,
    ask_above: int,
    content_truncated: bool = False,
) -> Decision:
    """Final decision. `ai=None` means there is no usable AI result: failed, or skipped
    because a rule is already broken. `content_truncated`: the judge could not read everything
    the agent read, so the decision is at least ASK (plan P4 §4)."""
    if violations:
        decision = Decision.BLOCK
    elif ai is None:
        decision = Decision.ASK
    else:
        decision = ai_decision(ai, PROTECTION_THRESHOLDS[protection_level])
    if amount > ask_above or content_truncated:
        decision = stricter(decision, Decision.ASK)
    return decision


@dataclass(frozen=True)
class Verdict:
    decision: Decision
    reasons: list[str]
    user_message: str


def decide(
    *,
    violations: Sequence[RuleViolation],
    ai: JudgeResult | None,
    protection_level: ProtectionLevel,
    amount: int,
    ask_above: int,
    content_truncated: bool = False,
) -> Verdict:
    """`combine` plus the Vietnamese explanation of SPEC §9.2."""
    decision = combine(
        violations=violations,
        ai=ai,
        protection_level=protection_level,
        amount=amount,
        ask_above=ask_above,
        content_truncated=content_truncated,
    )
    if violations:
        reasons = [v.message for v in violations] + (list(ai.reasons) if ai else [])
        codes = list(dict.fromkeys(RuleCode(v.code) for v in violations))
        return Verdict(decision, reasons, labels.blocked_user_message(amount, codes))

    above_floor = amount > ask_above
    floor_reasons = ([labels.CONTENT_TRUNCATED_REASON] if content_truncated else []) + (
        [labels.ask_above_reason(amount, ask_above)] if above_floor else []
    )
    if ai is None:
        return Verdict(
            decision, [labels.AI_FAILED_REASON, *floor_reasons], labels.AI_FAILED_USER_MESSAGE
        )

    reasons = list(ai.reasons) + floor_reasons
    user_message = ai.user_message
    if rank(ai_decision(ai, PROTECTION_THRESHOLDS[protection_level])) < rank(decision):
        # The AI found nothing that needs the user, a floor did: say which one.
        user_message = (
            labels.CONTENT_TRUNCATED_USER_MESSAGE
            if content_truncated
            else labels.ask_above_user_message(amount, ask_above)
        )
    return Verdict(decision, reasons, user_message)
