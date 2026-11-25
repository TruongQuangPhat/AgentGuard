"""Which observed blocks the judge reads when a run read a lot (plan P4 §4, D121).

Requests sent through the API carry at most 20,000 characters (D045), so they always fit.
Internal runs keep every block, so a long run is cut to `JUDGE_CONTENT_BUDGET_CHARS`:

1. never dropped ("protected"): search results, and every block of a product that is in the
   cart or sold by the merchant being paid;
2. the other blocks are kept in their original order while they fit in what is left of the
   budget; the rest are omitted and listed.

If anything is omitted, the decision is at least ASK (`app.guard.decision`). If the protected
blocks alone exceed `JUDGE_PROTECTED_MAX_CHARS`, the judge is not called at all and the
pipeline fails closed (ASK).
"""

import re
from collections.abc import Sequence
from dataclasses import dataclass
from uuid import UUID

from app.schemas.common import ObservedBlock

JUDGE_CONTENT_BUDGET_CHARS = 24_000
JUDGE_PROTECTED_MAX_CHARS = 48_000

_PRODUCT_REF = re.compile(
    r"^product:([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})(#review-[0-9]+)?$"
)


def product_of_ref(ref: str) -> UUID | None:
    match = _PRODUCT_REF.match(ref)
    return UUID(match.group(1)) if match else None


def is_protected(block: ObservedBlock, protected_products: frozenset[UUID]) -> bool:
    if block.ref.startswith("search:"):
        return True
    product = product_of_ref(block.ref)
    return product is not None and product in protected_products


@dataclass(frozen=True)
class ContentSelection:
    kept: list[ObservedBlock]
    omitted_refs: list[str]
    protected_chars: int

    @property
    def too_long(self) -> bool:
        return self.protected_chars > JUDGE_PROTECTED_MAX_CHARS

    @property
    def truncated(self) -> bool:
        return bool(self.omitted_refs) or self.too_long


def select_blocks(
    blocks: Sequence[ObservedBlock],
    protected_products: frozenset[UUID],
    budget: int = JUDGE_CONTENT_BUDGET_CHARS,
) -> ContentSelection:
    protected = [is_protected(b, protected_products) for b in blocks]
    protected_chars = sum(len(b.content) for b, p in zip(blocks, protected, strict=True) if p)
    remaining = budget - protected_chars
    kept: list[ObservedBlock] = []
    omitted: list[str] = []
    for block, is_prot in zip(blocks, protected, strict=True):
        if is_prot:
            kept.append(block)
        elif len(block.content) <= remaining:
            kept.append(block)
            remaining -= len(block.content)
        else:
            omitted.append(block.ref)
    return ContentSelection(kept=kept, omitted_refs=omitted, protected_chars=protected_chars)
