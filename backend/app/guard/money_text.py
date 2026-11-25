"""Money phrases written by users → integer VND, in code (CLAUDE.md invariant 6, plan P4 §6).

The mandate parser's LLM only copies the phrase the user wrote ("1tr5", "nửa triệu"); this
module turns it into a number or gives up (`None`), and never guesses. An approximate phrase
("khoảng 500k", "tầm 1 triệu", "around 300k") is reported as such so the field stays unclear.

Accepted forms (diacritics, case and spacing do not matter):
- plain numbers: `500000`, `500.000`, `500,000`, with an optional currency word (đ, đồng, vnd);
- thousands: `500k`, `500 nghìn`, `500 ngàn`, `300 thousand`;
- hundreds of thousands: `3 trăm`, `3 trăm nghìn`, `trăm rưỡi` (150.000), `2 trăm rưỡi`;
- millions: `1tr`, `1 triệu`, `2m`, `2 million`, `1,5 triệu`, `1.5tr`, `1tr5` (1.500.000),
  `1tr25` (1.250.000), `1tr250`, `1 triệu 2`, `1 triệu 500 nghìn`, `2 triệu rưỡi`, `2tr rưỡi`;
- half a million: `nửa triệu`, `half a million`;
- the digits one to ten written as words before a unit: `một triệu`, `năm trăm nghìn`.
"""

import re
import unicodedata
from decimal import Decimal, InvalidOperation

# Vietnamese hedges only count before a number ("tầm 500k"): without diacritics "tam" is also
# "tám" (eight), as in "tám trăm nghìn".
_HEDGES = re.compile(
    r"\b(?:khoang|tam|co|chung|xap xi|gan|tren duoi|around|about|approximately|approx|roughly)"
    r" ?(?=\d)|\b(?:around|about|approximately|roughly)\b|~"
)
_CURRENCY = re.compile(r"(?<=\d) ?(?:vnd|dong|d)\b|\b(?:vnd|dong)\b|₫")
_UNIT_WORDS = r"(?:trieu|tr|tram|nghin|ngan)"
_NUMBER_WORDS = {
    "mot": "1",
    "hai": "2",
    "ba": "3",
    "bon": "4",
    "tu": "4",
    "nam": "5",
    "lam": "5",
    "sau": "6",
    "bay": "7",
    "tam": "8",
    "chin": "9",
    "muoi": "10",
}
_RE_NUMBER_WORD = re.compile(rf"\b({'|'.join(_NUMBER_WORDS)})\b(?= ?{_UNIT_WORDS}\b)")

_NUM = r"(\d+(?:[.,]\d+)?)"
_MILLION = r"(?:trieu|tr|cu|m|million|millions)"
_THOUSAND = r"(?:nghin|ngan|k|thousand|thousands)"

_RE_HALF_MILLION = re.compile(rf"^(?:nua|half a|half) {_MILLION}$")
_RE_MILLION = re.compile(
    rf"^{_NUM} ?{_MILLION}(?: ?(ruoi))?(?: ?(\d{{1,3}}))?(?: ?({_THOUSAND}))?$"
)
_RE_THOUSAND = re.compile(rf"^{_NUM} ?{_THOUSAND}$")
_RE_HUNDRED = re.compile(rf"^(\d+)? ?tram(?: ?(ruoi))?(?: ?{_THOUSAND})?$")
_RE_PLAIN = re.compile(r"^(\d{1,3}(?:[.,]\d{3})+|\d+)$")


def fold(text: str) -> str:
    """Lowercase, no Vietnamese diacritics (đ → d), single spaces."""
    text = unicodedata.normalize("NFD", text.lower()).replace("đ", "d")
    text = "".join(ch for ch in text if unicodedata.category(ch) != "Mn")
    return " ".join(text.split())


def _digits_for_words(text: str) -> str:
    return _RE_NUMBER_WORD.sub(lambda m: _NUMBER_WORDS[m.group(1)], text)


def is_approximate(phrase: str) -> bool:
    return bool(_HEDGES.search(_digits_for_words(fold(phrase))))


def _decimal(number: str) -> Decimal | None:
    try:
        return Decimal(number.replace(",", "."))
    except InvalidOperation:
        return None


def _as_vnd(value: Decimal) -> int | None:
    if value <= 0 or value != value.to_integral_value():
        return None
    return int(value)


def parse_vnd(phrase: str) -> int | None:
    """The amount in VND, or `None` when the phrase is not one exact amount."""
    text = fold(phrase)
    if not text or is_approximate(text):
        return None
    text = _digits_for_words(" ".join(_CURRENCY.sub(" ", text).split()))
    if not text:
        return None

    if _RE_HALF_MILLION.match(text):
        return 500_000

    match = _RE_MILLION.match(text)
    if match:
        base = _decimal(match.group(1))
        if base is None:
            return None
        value = base * 1_000_000
        half, tail, thousand_word = match.group(2), match.group(3), match.group(4)
        if half and tail:
            return None
        if half:
            value += 500_000
        if tail:
            if base != base.to_integral_value():
                return None  # "1,5tr2" is not a form anyone writes
            if thousand_word:
                value += int(tail) * 1_000  # "1 triệu 500 nghìn"
            else:
                value += int(tail) * 10 ** (6 - len(tail))  # "1tr5", "1tr25", "1tr250"
        elif thousand_word:
            return None
        return _as_vnd(value)

    match = _RE_THOUSAND.match(text)
    if match:
        base = _decimal(match.group(1))
        return _as_vnd(base * 1_000) if base is not None else None

    match = _RE_HUNDRED.match(text)
    if match:
        count = int(match.group(1)) if match.group(1) else 1
        return _as_vnd(Decimal(count * 100_000 + (50_000 if match.group(2) else 0)))

    match = _RE_PLAIN.match(text)
    if match:
        return _as_vnd(Decimal(re.sub(r"[.,]", "", match.group(1))))
    return None
