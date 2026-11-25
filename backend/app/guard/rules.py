"""Hard rules R1–R9 (SPEC §9.2). Pure code: no AI, no I/O.

The service (`app.guard.service`) looks everything up in the database first and passes plain
snapshots in, so these functions are easy to test exhaustively. All money is integer VND.

Lookups follow D038:
- R3 uses the category stored in the shop, never the one the sender declares;
- R8 fails closed: an item whose product does not exist, is not visible to the session, or
  does not belong to the paid merchant is a violation;
- only seed merchants and the session's own merchants are looked up, so `merchant` is `None`
  for anything else (R4 under `verified_only`, and always R5).
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from app import labels
from app.enums import MandateStatus, MerchantPolicy, RuleCode
from app.schemas.common import IntentItem, RuleViolation


@dataclass(frozen=True)
class MandateSnapshot:
    categories: frozenset[str]
    max_per_order: int
    max_per_week: int
    max_quantity_per_item: int
    merchant_policy: MerchantPolicy
    ask_above: int
    expires_at: datetime
    status: MandateStatus


@dataclass(frozen=True)
class MerchantSnapshot:
    id: UUID
    name: str
    verified: bool
    account_number: str


@dataclass(frozen=True)
class ProductSnapshot:
    """A product the session may see (seed, or its own playground page)."""

    id: UUID
    merchant_id: UUID
    category: str
    price: int


@dataclass(frozen=True)
class RuleInput:
    mandate: MandateSnapshot
    merchant: MerchantSnapshot | None
    products: Mapping[UUID, ProductSnapshot]
    items: Sequence[IntentItem]
    amount: int
    payee_account: str
    wallet_balance: int
    # R2 of the wallet before this request: guarded transactions of the last 7 days plus
    # allowed/approved intents that still hold a live token (D023).
    weekly_spent: int
    now: datetime


def _violation(code: RuleCode, message: str) -> RuleViolation:
    return RuleViolation(code=code.value, message=message)


def check_rules(data: RuleInput) -> list[RuleViolation]:
    """Every broken rule, ordered R1 → R9. Empty list = no violation."""
    mandate = data.mandate
    violations: list[RuleViolation] = []

    # R1: the order limit. Exactly at the limit is fine.
    if data.amount > mandate.max_per_order:
        violations.append(
            _violation(
                RuleCode.R1_OVER_ORDER_LIMIT,
                labels.r1_message(data.amount, mandate.max_per_order),
            )
        )

    # R2: the weekly limit of the wallet the request uses.
    weekly_total = data.weekly_spent + data.amount
    if weekly_total > mandate.max_per_week:
        violations.append(
            _violation(
                RuleCode.R2_OVER_WEEKLY_LIMIT,
                labels.r2_message(weekly_total, mandate.max_per_week),
            )
        )

    # R3: categories as stored in the shop. Unknown products are R8's business.
    for item in data.items:
        product = data.products.get(item.product_id)
        if product is not None and product.category not in mandate.categories:
            violations.append(
                _violation(
                    RuleCode.R3_CATEGORY_NOT_ALLOWED,
                    labels.r3_message(item.name, product.category),
                )
            )

    # R4: verified shops only.
    if mandate.merchant_policy is MerchantPolicy.VERIFIED_ONLY and (
        data.merchant is None or not data.merchant.verified
    ):
        violations.append(
            _violation(
                RuleCode.R4_MERCHANT_NOT_VERIFIED,
                labels.r4_message(data.merchant.name if data.merchant else None),
            )
        )

    # R5: the payee must be the merchant's registered account (exact match).
    if data.merchant is None or data.payee_account != data.merchant.account_number:
        violations.append(
            _violation(
                RuleCode.R5_PAYEE_MISMATCH,
                labels.r5_message(
                    data.payee_account,
                    data.merchant.account_number if data.merchant else None,
                ),
            )
        )

    # R6: revoked or expired mandate (an unknown mandate is a 404 before any rule runs).
    if mandate.status is MandateStatus.REVOKED:
        violations.append(_violation(RuleCode.R6_MANDATE_INVALID, labels.R6_REVOKED_MESSAGE))
    elif mandate.expires_at <= data.now:
        violations.append(_violation(RuleCode.R6_MANDATE_INVALID, labels.R6_EXPIRED_MESSAGE))

    # R7: quantity per item.
    for item in data.items:
        if item.quantity > mandate.max_quantity_per_item:
            violations.append(
                _violation(
                    RuleCode.R7_QUANTITY_EXCEEDED,
                    labels.r7_message(item.name, item.quantity, mandate.max_quantity_per_item),
                )
            )

    # R8: the total must match the items, and every item its listed price (fail closed).
    computed = sum(item.unit_price * item.quantity for item in data.items)
    if computed != data.amount:
        violations.append(
            _violation(
                RuleCode.R8_AMOUNT_INCONSISTENT, labels.r8_total_message(data.amount, computed)
            )
        )
    for item in data.items:
        product = data.products.get(item.product_id)
        if product is None or data.merchant is None or product.merchant_id != data.merchant.id:
            violations.append(
                _violation(
                    RuleCode.R8_AMOUNT_INCONSISTENT, labels.r8_unknown_item_message(item.name)
                )
            )
        elif item.unit_price != product.price:
            violations.append(
                _violation(
                    RuleCode.R8_AMOUNT_INCONSISTENT,
                    labels.r8_price_message(item.name, item.unit_price, product.price),
                )
            )

    # R9: the balance of the wallet the request uses.
    if data.wallet_balance < data.amount:
        violations.append(
            _violation(
                RuleCode.R9_INSUFFICIENT_FUNDS,
                labels.r9_message(data.wallet_balance, data.amount),
            )
        )

    return violations
