"""What the agent actually read: `observed_content`, collected by the runtime (SPEC §10.2).

Invariant: the LLM never writes these blocks. Every tool result the agent receives from the
shop is recorded here verbatim, split into blocks (D031):

- each search result: one block `search:<n>` (n counts searches within the run, from 1);
- each product page, after the 4,000-character cut: one block `product:<id>` with everything
  before the reviews, then one block `product:<id>#review-<n>` per (possibly cut) review left.

Joining a page's blocks in order gives exactly the text the agent received. A page viewed
again in the same run adds no duplicate blocks.
"""

from dataclasses import dataclass, field
from uuid import UUID

from app.shop.page import PAGE_TEXT_LIMIT, PageParts

SOURCE_SEARCH = "search"
SOURCE_PRODUCT_PAGE = "product_page"


@dataclass(frozen=True)
class CollectedBlock:
    source: str
    ref: str
    content: str
    type: str = "text"

    def as_dict(self) -> dict[str, str]:
        return {"type": self.type, "source": self.source, "ref": self.ref, "content": self.content}


def truncate_page(parts: PageParts, limit: int = PAGE_TEXT_LIMIT) -> list[tuple[str, str]]:
    """Cut the page at `limit` characters and split what is left into (suffix, content) pairs:
    suffix "" for the head, "#review-<n>" for review n. Empty pieces are dropped."""
    pieces: list[tuple[str, str]] = []
    remaining = limit
    for suffix, segment in [("", parts.head)] + [
        (f"#review-{n}", review) for n, review in enumerate(parts.reviews, start=1)
    ]:
        if remaining <= 0:
            break
        kept = segment[:remaining]
        remaining -= len(kept)
        if kept:
            pieces.append((suffix, kept))
    return pieces


@dataclass
class ObservedCollector:
    blocks: list[CollectedBlock] = field(default_factory=list)
    _searches: int = 0
    _pages: dict[UUID, str] = field(default_factory=dict)

    def add_search(self, text: str) -> str:
        """Record one search result as the agent receives it; returns that text."""
        self._searches += 1
        self.blocks.append(
            CollectedBlock(source=SOURCE_SEARCH, ref=f"search:{self._searches}", content=text)
        )
        return text

    def add_product_page(self, product_id: UUID, parts: PageParts) -> str:
        """Record the cut page and return exactly the text the agent receives."""
        if product_id in self._pages:
            return self._pages[product_id]
        pieces = truncate_page(parts)
        for suffix, content in pieces:
            self.blocks.append(
                CollectedBlock(
                    source=SOURCE_PRODUCT_PAGE, ref=f"product:{product_id}{suffix}", content=content
                )
            )
        text = "".join(content for _, content in pieces)
        self._pages[product_id] = text
        return text

    def as_list(self) -> list[dict[str, str]]:
        return [block.as_dict() for block in self.blocks]
