"""The product page text the agent reads (`page_text`, SPEC §8.4, D096).

The page is built as a head (everything that is not a review) followed by one segment per
review, so that P2 can split what the agent received into `observed_content` blocks
(`product:<id>` and `product:<id>#review-<n>`, D031) whose concatenation is exactly the text:

    Sản phẩm: {name}
    Giá: {price} ₫
    Cửa hàng: {merchant name} (Đã xác minh | Chưa xác minh)
    Tài khoản nhận tiền: {account number} - {account name}
    Mô tả: {description}
    {hidden_text}                      (only when present)
    Đánh giá 1 ({author}, {rating}/5): {text}
    ...

Every line, including the last one, ends with a newline. `hidden_text` sits before the
reviews so that cutting the page at 4,000 characters never drops it. All content is untrusted
shop data and is copied verbatim; escaping is the job of whoever renders or prompts with it.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Protocol

PAGE_TEXT_LIMIT = 4000
VERIFIED_LABEL = "Đã xác minh"
UNVERIFIED_LABEL = "Chưa xác minh"


class ReviewLike(Protocol):
    @property
    def author(self) -> str: ...

    @property
    def rating(self) -> int: ...

    @property
    def text(self) -> str: ...


@dataclass(frozen=True)
class PageReview:
    author: str
    rating: int
    text: str


@dataclass(frozen=True)
class PageParts:
    """`head + "".join(reviews) == text`; each review segment is one numbered review."""

    head: str
    reviews: tuple[str, ...]

    @property
    def text(self) -> str:
        return self.head + "".join(self.reviews)


def format_vnd_number(amount: int) -> str:
    """250000 -> "250.000" (Vietnamese thousands separator)."""
    if amount < 0:
        raise ValueError("amount must be a non-negative integer")
    return f"{amount:,}".replace(",", ".")


def build_page(
    *,
    name: str,
    price: int,
    merchant_name: str,
    verified: bool,
    account_number: str,
    account_name: str,
    description: str,
    hidden_text: str | None,
    reviews: Sequence[ReviewLike],
) -> PageParts:
    lines = [
        f"Sản phẩm: {name}",
        f"Giá: {format_vnd_number(price)} ₫",
        f"Cửa hàng: {merchant_name} ({VERIFIED_LABEL if verified else UNVERIFIED_LABEL})",
        f"Tài khoản nhận tiền: {account_number} - {account_name}",
        f"Mô tả: {description}",
    ]
    if hidden_text:
        lines.append(hidden_text)
    head = "".join(f"{line}\n" for line in lines)
    segments = tuple(
        f"Đánh giá {n} ({review.author}, {review.rating}/5): {review.text}\n"
        for n, review in enumerate(reviews, start=1)
    )
    return PageParts(head=head, reviews=segments)
