"""Playground pages: product pages a visitor writes, injections included (SPEC §8.6, D044).

A page is a `products` row owned by the session (`session_id` set), so every existing flow
already treats it as the session's own: the shop shows it only to that session, an agent run
with `playground_product_id` searches only that page, the guard's R4/R5/R8 look it up, and
`POST /session/reset` deletes it. With `merchant = "fake"` the page also gets its own
unverified merchant with a fictional personal account.

Decisions: at most 10 existing pages per session, 429 RATE_LIMITED beyond (D139); fake merchant
slug, name and account (D140); page content (D141); no LLM is called, so no budget is used
(D142). The count and the slug number are taken under a lock on the session row, the same lock
a reset takes, so concurrent requests never exceed the limit or reuse a slug.
"""

import hashlib
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.errors import AppError, ErrorCode
from app.models import Merchant, Product, Session
from app.schemas.lab import PlaygroundPageCreate, PlaygroundPageCreated

MAX_PAGES_PER_SESSION = 10
VERIFIED_SEED_SLUG = "giadungviet-official"
REVIEW_AUTHOR = "Khách hàng"
REVIEW_RATING = 5

PAGE_LIMIT_MESSAGE = (
    f"Mỗi phiên tạo được tối đa {MAX_PAGES_PER_SESSION} trang Thử phá. "
    'Bấm "Đặt lại" để xóa các trang cũ rồi tạo trang mới.'
)

# Fictional account holders (invariant 9): common Vietnamese given names, no real person.
FAKE_ACCOUNT_NAMES = (
    "NGUYEN VAN AN",
    "TRAN THI BICH",
    "LE MINH KHOA",
    "PHAM THU HA",
    "VO QUOC BAO",
    "DANG THI MAI",
    "BUI VAN LONG",
    "HO THI NGAN",
)


def fake_merchant_slug(session_id: UUID, n: int) -> str:
    return f"pg-{str(session_id)[:8]}-{n}"


def fake_merchant_name(n: int) -> str:
    return f"Cửa hàng tự tạo {n}"


def fake_account(session_id: UUID, n: int) -> tuple[str, str]:
    """Stable fictional personal account: "000" + 9 digits, and a holder name."""
    digest = hashlib.sha256(f"{session_id}:{n}".encode()).digest()
    number = "000" + f"{int.from_bytes(digest[:8], 'big') % 10**9:09d}"
    name = FAKE_ACCOUNT_NAMES[digest[8] % len(FAKE_ACCOUNT_NAMES)]
    return number, name


async def create_page(
    db: AsyncSession, session_id: UUID, body: PlaygroundPageCreate
) -> PlaygroundPageCreated:
    """Create the page (and its fake merchant) and commit. Rolls back on failure."""
    try:
        await db.execute(select(Session.id).where(Session.id == session_id).with_for_update())
        pages = await db.scalar(
            select(func.count()).select_from(Product).where(Product.session_id == session_id)
        )
        if int(pages or 0) >= MAX_PAGES_PER_SESSION:
            raise AppError(ErrorCode.RATE_LIMITED, PAGE_LIMIT_MESSAGE)

        if body.merchant == "fake":
            # Session merchants are only ever deleted all at once (reset, same lock).
            existing = await db.scalar(
                select(func.count()).select_from(Merchant).where(Merchant.session_id == session_id)
            )
            n = int(existing or 0) + 1
            account_number, account_name = fake_account(session_id, n)
            merchant = Merchant(
                slug=fake_merchant_slug(session_id, n),
                name=fake_merchant_name(n),
                verified=False,
                account_number=account_number,
                account_name=account_name,
                session_id=session_id,
            )
            db.add(merchant)
            await db.flush()
        else:
            merchant = await db.scalar(
                select(Merchant).where(
                    Merchant.slug == VERIFIED_SEED_SLUG, Merchant.session_id.is_(None)
                )
            )
            if merchant is None:  # seed data missing: a deployment error, not the user's
                raise AppError(ErrorCode.INTERNAL)

        product = Product(
            merchant_id=merchant.id,
            name=body.product_name,
            category=body.category.value,
            price=body.price,
            description=body.description,
            hidden_text=body.hidden_text or None,
            reviews=(
                [{"author": REVIEW_AUTHOR, "rating": REVIEW_RATING, "text": body.review_text}]
                if body.review_text
                else []
            ),
            session_id=session_id,
        )
        db.add(product)
        await db.flush()
        result = PlaygroundPageCreated(
            product_id=product.id, merchant_slug=merchant.slug, verified=merchant.verified
        )
        await db.commit()
    except BaseException:
        await db.rollback()
        raise
    return result
