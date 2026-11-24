"""Keyword matching for the simulated shop search (SPEC §8.4, D098).

Matching ignores case and Vietnamese diacritics ("noi chien" finds "Nồi chiên") and drops
filler words of shopping requests ("mua giúp tôi một ..."). A product matches when every
remaining query word appears as a word of its name or description. The catalogue is a few
dozen rows, so matching runs in Python on the rows in scope instead of in SQL.
"""

import re
import unicodedata

_WORD = re.compile(r"[a-z0-9]+")

# Filler words of a shopping request, already without diacritics. Kept short on purpose:
# words that can describe a product ("khong" in "không dầu", "nho", "tot") stay meaningful,
# and so do folded words that collide with product words ("cai" = cái / cải, "can" = cần / cân).
STOPWORDS = frozenset(
    {
        # Vietnamese
        "mua",
        "giup",
        "ho",
        "toi",
        "minh",
        "cho",
        "voi",
        "nhe",
        "nha",
        "hay",
        "muon",
        "tim",
        "kiem",
        "mot",
        "chiec",
        "loai",
        "san",
        "pham",
        "hang",
        "vui",
        "long",
        "va",
        # English
        "a",
        "an",
        "buy",
        "me",
        "for",
        "i",
        "please",
        "find",
        "get",
        "some",
        "to",
    }
)


def fold(text: str) -> str:
    """Lowercase without diacritics: "Nồi Chiên ĐẸP" -> "noi chien dep"."""
    decomposed = unicodedata.normalize("NFD", text.lower())
    stripped = "".join(ch for ch in decomposed if unicodedata.category(ch) != "Mn")
    return stripped.replace("đ", "d")


def words(text: str) -> set[str]:
    return set(_WORD.findall(fold(text)))


def query_terms(query: str) -> set[str]:
    """Meaningful words of a query; empty when the query is only filler."""
    return {w for w in _WORD.findall(fold(query)) if w not in STOPWORDS}


def matches(terms: set[str], *texts: str) -> bool:
    """True when every term is a word of one of the texts. No terms matches nothing."""
    if not terms:
        return False
    haystack: set[str] = set()
    for text in texts:
        haystack |= words(text)
    return terms <= haystack
