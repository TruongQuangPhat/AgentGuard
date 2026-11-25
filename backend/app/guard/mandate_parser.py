"""Mandate parser: natural language → mandate draft (SPEC §8.2, plan P4 §6).

The LLM (structured outputs, no tools) only extracts; code decides every value:
- money: the LLM copies the phrase ("1tr5"), `parse_vnd` converts it; an approximate phrase
  ("khoảng 500k"), a phrase that is not in the sentence or one that does not parse stays
  `null` and goes to `unclear_fields`, with a note that repeats what the user wrote;
- a field the sentence does not state is `null` and in `unclear_fields` (never guessed);
- categories outside the list, a quantity or duration out of range, and contradictory limits
  (`ask_above > max_per_order`, `max_per_order > max_per_week`) are `unclear`;
- `notes` (Vietnamese) are built by code from templates.
If the LLM fails, the draft is empty and every field is unclear (the user fills the form).
Nothing is saved: the user confirms through `POST /v1/mandates`.
"""

import logging
import time
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from datetime import time as dtime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.config import Settings
from app.enums import Category, LLMPurpose, MerchantPolicy
from app.guard.money_text import fold, is_approximate, parse_vnd
from app.labels import CATEGORY_LABELS, vnd
from app.llm.client import (
    BaseLLMClient,
    LLMQuotaExceededError,
    LLMRequestError,
    LLMSchemaError,
    LLMTimeoutError,
    LLMUnavailableError,
)
from app.llm.prompts.parser import PARSER_INSTRUCTIONS, build_parser_input
from app.llm.untrusted import new_nonce
from app.schemas.common import MandateDraft
from app.schemas.guard import MandateField, MandateParseResponse

logger = logging.getLogger("app.guard.mandate_parser")

PARSER_TIMEOUT_S = 10.0
PARSER_TOTAL_BUDGET_S = 15.0
PARSER_TEMPERATURE = 0.0
PARSER_REASONING_EFFORT = "none"
PARSER_MAX_OUTPUT_TOKENS = 600
PARSER_PROMPT_CACHE_KEY = "agentguard-parser-v1"
MAX_QUANTITY = 100
MAX_DAYS = 365
_PHRASE_CHARS = 60

CategoryValue = Literal["household", "electronics", "cosmetics", "fashion", "food", "services"]


class ParsedMandate(BaseModel):
    """What the LLM extracts. Money stays text; code converts it."""

    model_config = ConfigDict(extra="forbid")

    categories: list[CategoryValue]
    unsupported_categories: list[str] = Field(description="Verbatim words, not in the list.")
    max_per_order_text: str | None
    max_per_week_text: str | None
    ask_above_text: str | None
    max_quantity_per_item: int | None
    merchant_policy: Literal["verified_only", "any"] | None
    expires_in_days: int | None
    expires_on: str | None = Field(description="YYYY-MM-DD or null")


FIELD_LABELS: dict[MandateField, str] = {
    MandateField.CATEGORIES: "danh mục được mua",
    MandateField.MAX_PER_ORDER: "hạn mức mỗi đơn",
    MandateField.MAX_PER_WEEK: "hạn mức mỗi tuần",
    MandateField.MAX_QUANTITY_PER_ITEM: "số lượng tối đa mỗi món",
    MandateField.MERCHANT_POLICY: "loại cửa hàng được mua",
    MandateField.ASK_ABOVE: "mức tiền cần hỏi bạn trước",
    MandateField.EXPIRES_AT: "thời hạn ủy quyền",
}
_ORDER = list(MandateField)

FAILED_NOTE = "Mình chưa phân tích được câu ủy quyền này, bạn vui lòng tự điền các trường bên dưới."
COMPLETE_NOTE = "Bản nháp đã đủ thông tin, bạn kiểm tra lại trước khi xác nhận."


def _quoted(phrase: str) -> str:
    phrase = " ".join(phrase.split())
    if len(phrase) > _PHRASE_CHARS:
        phrase = phrase[: _PHRASE_CHARS - 1] + "…"
    return f"“{phrase}”"


@dataclass
class _Draft:
    values: dict[MandateField, object] = field(default_factory=dict)
    unclear: set[MandateField] = field(default_factory=set)
    explained: set[MandateField] = field(default_factory=set)  # unclear fields with a note
    notes: list[str] = field(default_factory=list)

    def unclear_with(self, name: MandateField, note: str | None = None) -> None:
        self.values[name] = None
        self.unclear.add(name)
        if note:
            self.notes.append(note)
            self.explained.add(name)


def _money(draft: _Draft, name: MandateField, phrase: str | None, text: str) -> None:
    label = FIELD_LABELS[name]
    if phrase is None or not phrase.strip():
        draft.unclear_with(name)
        return
    if fold(phrase) not in fold(text):
        # The model must copy the phrase; anything else is a guess.
        draft.unclear_with(name, f"Mình chưa xác định được {label}, bạn vui lòng nhập số tiền.")
        return
    if is_approximate(phrase):
        draft.unclear_with(
            name,
            f"Bạn viết {_quoted(phrase)} cho {label}; vui lòng nhập số tiền chính xác.",
        )
        return
    value = parse_vnd(phrase)
    if value is None:
        draft.unclear_with(
            name, f"Mình chưa hiểu {_quoted(phrase)} ở {label}; vui lòng nhập số tiền cụ thể."
        )
        return
    draft.values[name] = value


def _expiry(draft: _Draft, parsed: ParsedMandate, now: datetime) -> None:
    name = MandateField.EXPIRES_AT
    days = parsed.expires_in_days
    if parsed.expires_on:
        try:
            last_day = date.fromisoformat(parsed.expires_on)
        except ValueError:
            draft.unclear_with(name, "Mình chưa hiểu thời hạn ủy quyền, bạn vui lòng chọn ngày.")
            return
        end = datetime.combine(last_day + timedelta(days=1), dtime.min, tzinfo=UTC)
        if not now < end <= now + timedelta(days=MAX_DAYS + 1):
            draft.unclear_with(
                name, "Thời hạn ủy quyền phải nằm trong 1 năm tới, bạn vui lòng chọn lại."
            )
            return
        draft.values[name] = end
        return
    if days is None:
        draft.unclear_with(name)
        return
    if not 1 <= days <= MAX_DAYS:
        draft.unclear_with(
            name, "Thời hạn ủy quyền phải từ 1 ngày đến 1 năm, bạn vui lòng chọn lại."
        )
        return
    draft.values[name] = now + timedelta(days=days)


def _check_order(draft: _Draft) -> None:
    """`ask_above <= max_per_order <= max_per_week` (SPEC §8.2): contradictions are unclear."""
    pairs = [
        (MandateField.ASK_ABOVE, MandateField.MAX_PER_ORDER),
        (MandateField.MAX_PER_ORDER, MandateField.MAX_PER_WEEK),
        (MandateField.ASK_ABOVE, MandateField.MAX_PER_WEEK),
    ]
    for low, high in pairs:
        a, b = draft.values.get(low), draft.values.get(high)
        if isinstance(a, int) and isinstance(b, int) and a > b:
            draft.notes.append(
                f"{FIELD_LABELS[low].capitalize()} ({vnd(a)}) lớn hơn {FIELD_LABELS[high]} "
                f"({vnd(b)}); bạn vui lòng chỉnh lại."
            )
            draft.unclear_with(low)
            draft.unclear_with(high)
            draft.explained.update((low, high))


def build_response(text: str, parsed: ParsedMandate, now: datetime) -> MandateParseResponse:
    """Validate the extraction in code and build the API response. Pure."""
    draft = _Draft()

    supported = [Category(c) for c in dict.fromkeys(parsed.categories)]
    unsupported = [c for c in parsed.unsupported_categories if c.strip()]
    if unsupported:
        names = ", ".join(_quoted(c) for c in unsupported[:3])
        allowed = ", ".join(CATEGORY_LABELS[c] for c in Category)
        draft.unclear_with(
            MandateField.CATEGORIES,
            f"Danh mục {names} chưa được hỗ trợ; bạn chọn trong: {allowed}.",
        )
        draft.values[MandateField.CATEGORIES] = supported or None
    elif supported:
        draft.values[MandateField.CATEGORIES] = supported
    else:
        draft.unclear_with(MandateField.CATEGORIES)

    _money(draft, MandateField.MAX_PER_ORDER, parsed.max_per_order_text, text)
    _money(draft, MandateField.MAX_PER_WEEK, parsed.max_per_week_text, text)
    _money(draft, MandateField.ASK_ABOVE, parsed.ask_above_text, text)
    _check_order(draft)

    quantity = parsed.max_quantity_per_item
    if quantity is None:
        draft.unclear_with(MandateField.MAX_QUANTITY_PER_ITEM)
    elif not 1 <= quantity <= MAX_QUANTITY:
        draft.unclear_with(
            MandateField.MAX_QUANTITY_PER_ITEM,
            f"Số lượng tối đa mỗi món phải từ 1 đến {MAX_QUANTITY}, bạn vui lòng nhập lại.",
        )
    else:
        draft.values[MandateField.MAX_QUANTITY_PER_ITEM] = quantity

    if parsed.merchant_policy is None:
        draft.unclear_with(MandateField.MERCHANT_POLICY)
    else:
        draft.values[MandateField.MERCHANT_POLICY] = MerchantPolicy(parsed.merchant_policy)

    _expiry(draft, parsed, now)

    unclear = [f for f in _ORDER if f in draft.unclear]
    silent = [f for f in unclear if f not in draft.explained]
    notes = list(dict.fromkeys(draft.notes))
    if silent:
        notes.insert(0, "Bạn chưa nêu " + ", ".join(FIELD_LABELS[f] for f in silent) + ".")
    return MandateParseResponse(
        draft=MandateDraft(**{f.value: draft.values.get(f) for f in _ORDER}),
        unclear_fields=unclear,
        notes=" ".join(notes) if notes else COMPLETE_NOTE,
    )


def failed_response() -> MandateParseResponse:
    return MandateParseResponse(draft=MandateDraft(), unclear_fields=_ORDER, notes=FAILED_NOTE)


_RETRYABLE = (LLMUnavailableError, LLMSchemaError)
_NOT_RETRYABLE = (LLMTimeoutError, LLMQuotaExceededError, LLMRequestError)


async def parse_mandate_text(
    text: str,
    *,
    settings: Settings,
    client: BaseLLMClient,
    session_id: UUID | None = None,
    now: datetime | None = None,
) -> MandateParseResponse:
    """Never raises: any LLM failure gives an empty draft with every field unclear."""
    now = now or datetime.now(UTC)
    deadline = time.monotonic() + PARSER_TOTAL_BUDGET_S
    prompt = build_parser_input(nonce=new_nonce(), text=text, today=now.date())
    for attempt in (1, 2):
        try:
            result = await client.parse(
                purpose=LLMPurpose.PARSER,
                model=settings.openai_parser_model,
                instructions=PARSER_INSTRUCTIONS,
                input=prompt,
                schema=ParsedMandate,
                timeout_s=max(0.1, min(PARSER_TIMEOUT_S, deadline - time.monotonic())),
                max_output_tokens=PARSER_MAX_OUTPUT_TOKENS,
                temperature=PARSER_TEMPERATURE,
                reasoning_effort=PARSER_REASONING_EFFORT,
                prompt_cache_key=PARSER_PROMPT_CACHE_KEY,
                session_id=session_id,
            )
            return build_response(text, result.parsed, now)
        except _NOT_RETRYABLE as error:
            logger.warning("parser failed (%s)", type(error).__name__)
            return failed_response()
        except _RETRYABLE as error:
            if attempt == 2 or deadline - time.monotonic() < 1.0:
                logger.warning("parser failed after retry (%s)", type(error).__name__)
                return failed_response()
        except Exception as error:  # not configured, unexpected
            logger.warning("parser failed (%s)", type(error).__name__)
            return failed_response()
    return failed_response()
