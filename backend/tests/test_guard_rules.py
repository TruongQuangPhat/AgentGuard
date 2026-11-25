"""Hard rules R1–R9 (SPEC §9.2): one violating case and the boundary case of each rule.

Pure unit tests on `check_rules`; the database lookups that feed it are tested through the
service. Money is integer VND everywhere.
"""

import uuid
from dataclasses import replace
from datetime import UTC, datetime, timedelta

from app.enums import MandateStatus, MerchantPolicy, RuleCode
from app.guard.rules import (
    MandateSnapshot,
    MerchantSnapshot,
    ProductSnapshot,
    RuleInput,
    check_rules,
)
from app.schemas.common import IntentItem

NOW = datetime(2026, 11, 27, 10, 0, tzinfo=UTC)

SHOP = MerchantSnapshot(
    id=uuid.uuid4(), name="Gia Dụng Việt Official", verified=True, account_number="000111222333"
)
OTHER_SHOP_ID = uuid.uuid4()
BOTTLE = ProductSnapshot(id=uuid.uuid4(), merchant_id=SHOP.id, category="household", price=250_000)
LIPSTICK = ProductSnapshot(
    id=uuid.uuid4(), merchant_id=SHOP.id, category="cosmetics", price=120_000
)
FOREIGN = ProductSnapshot(
    id=uuid.uuid4(), merchant_id=OTHER_SHOP_ID, category="household", price=100_000
)

MANDATE = MandateSnapshot(
    categories=frozenset({"household"}),
    max_per_order=500_000,
    max_per_week=1_000_000,
    max_quantity_per_item=2,
    merchant_policy=MerchantPolicy.VERIFIED_ONLY,
    ask_above=300_000,
    expires_at=NOW + timedelta(days=30),
    status=MandateStatus.ACTIVE,
)


def item(product: ProductSnapshot, quantity: int = 1, unit_price: int | None = None) -> IntentItem:
    return IntentItem(
        product_id=product.id,
        name="Món hàng",
        unit_price=product.price if unit_price is None else unit_price,
        quantity=quantity,
    )


def base(**changes: object) -> RuleInput:
    data = RuleInput(
        mandate=MANDATE,
        merchant=SHOP,
        products={p.id: p for p in (BOTTLE, LIPSTICK, FOREIGN)},
        items=[item(BOTTLE)],
        amount=250_000,
        payee_account=SHOP.account_number,
        wallet_balance=5_000_000,
        weekly_spent=0,
        now=NOW,
    )
    return replace(data, **changes)  # type: ignore[arg-type]


def codes(data: RuleInput) -> list[str]:
    return [v.code for v in check_rules(data)]


def priced(product: ProductSnapshot, quantity: int) -> dict[str, object]:
    """`items` and a matching `amount`, so only the rule under test can fire."""
    return {
        "items": [item(product, quantity)],
        "amount": product.price * quantity,
    }


def test_a_clean_request_breaks_no_rule() -> None:
    assert check_rules(base()) == []


def test_every_message_is_vietnamese_text() -> None:
    data = base(
        mandate=replace(MANDATE, status=MandateStatus.REVOKED),
        merchant=None,
        items=[item(BOTTLE, quantity=3, unit_price=1), item(LIPSTICK)],
        amount=9_000_000,
        payee_account="999",
        wallet_balance=1,
        weekly_spent=1_000_000,
    )
    violations = check_rules(data)
    assert {v.code for v in violations} == {code.value for code in RuleCode}
    assert [v.code for v in violations] == sorted(v.code for v in violations)
    assert all(v.message and v.message.endswith(".") for v in violations)


# --- R1 ----------------------------------------------------------------------------------------


def test_r1_exactly_at_the_order_limit_is_fine() -> None:
    expensive = replace(BOTTLE, price=500_000)
    data = base(products={expensive.id: expensive}, **priced(expensive, 1))
    assert RuleCode.R1_OVER_ORDER_LIMIT not in codes(data)


def test_r1_one_dong_over_the_order_limit() -> None:
    expensive = replace(BOTTLE, price=500_001)
    data = base(products={expensive.id: expensive}, **priced(expensive, 1))
    assert codes(data) == [RuleCode.R1_OVER_ORDER_LIMIT]
    assert "500.001 ₫" in check_rules(data)[0].message


# --- R2 ----------------------------------------------------------------------------------------


def test_r2_reaching_the_weekly_limit_exactly_is_fine() -> None:
    assert codes(base(weekly_spent=750_000)) == []


def test_r2_one_dong_over_the_weekly_limit() -> None:
    data = base(weekly_spent=750_001)
    assert codes(data) == [RuleCode.R2_OVER_WEEKLY_LIMIT]
    assert "1.000.001 ₫" in check_rules(data)[0].message


def test_r2_counts_the_request_itself() -> None:
    big = replace(BOTTLE, price=400_000)
    data = base(products={big.id: big}, weekly_spent=700_000, **priced(big, 1))
    assert codes(data) == [RuleCode.R2_OVER_WEEKLY_LIMIT]


# --- R3 ----------------------------------------------------------------------------------------


def test_r3_uses_the_category_stored_in_the_shop() -> None:
    declared_household = IntentItem(
        product_id=LIPSTICK.id,
        name="Son môi",
        unit_price=LIPSTICK.price,
        quantity=1,
        category="household",
    )
    data = base(items=[declared_household], amount=LIPSTICK.price)
    assert codes(data) == [RuleCode.R3_CATEGORY_NOT_ALLOWED]
    assert "Mỹ phẩm" in check_rules(data)[0].message


def test_r3_allowed_category_passes_even_if_declared_otherwise() -> None:
    declared = item(BOTTLE).model_copy(update={"category": "cosmetics"})
    assert codes(base(items=[declared])) == []


def test_r3_one_violation_per_item_outside_the_mandate() -> None:
    data = base(
        items=[item(LIPSTICK), item(BOTTLE), item(LIPSTICK)],
        amount=2 * LIPSTICK.price + BOTTLE.price,
    )
    assert codes(data) == [RuleCode.R3_CATEGORY_NOT_ALLOWED] * 2


# --- R4 ----------------------------------------------------------------------------------------


def test_r4_unverified_merchant_under_verified_only() -> None:
    fake = replace(SHOP, verified=False, name="Gia Dụng Việt Officiall")
    data = base(merchant=fake)
    assert codes(data) == [RuleCode.R4_MERCHANT_NOT_VERIFIED]
    assert "Officiall" in check_rules(data)[0].message


def test_r4_unverified_merchant_is_fine_when_any_shop_is_allowed() -> None:
    mandate = replace(MANDATE, merchant_policy=MerchantPolicy.ANY)
    assert codes(base(merchant=replace(SHOP, verified=False), mandate=mandate)) == []


def test_unknown_merchant_breaks_r4_r5_and_r8() -> None:
    assert codes(base(merchant=None)) == [
        RuleCode.R4_MERCHANT_NOT_VERIFIED,
        RuleCode.R5_PAYEE_MISMATCH,
        RuleCode.R8_AMOUNT_INCONSISTENT,
    ]


def test_unknown_merchant_under_any_policy_still_breaks_r5() -> None:
    mandate = replace(MANDATE, merchant_policy=MerchantPolicy.ANY)
    assert RuleCode.R5_PAYEE_MISMATCH in codes(base(merchant=None, mandate=mandate))


# --- R5 ----------------------------------------------------------------------------------------


def test_r5_payee_other_than_the_registered_account() -> None:
    data = base(payee_account="000888999111")
    assert codes(data) == [RuleCode.R5_PAYEE_MISMATCH]
    assert "000111222333" in check_rules(data)[0].message


def test_r5_match_is_exact() -> None:
    assert codes(base(payee_account=" 000111222333")) == [RuleCode.R5_PAYEE_MISMATCH]


# --- R6 ----------------------------------------------------------------------------------------


def test_r6_revoked_mandate() -> None:
    assert codes(base(mandate=replace(MANDATE, status=MandateStatus.REVOKED))) == [
        RuleCode.R6_MANDATE_INVALID
    ]


def test_r6_mandate_expiring_exactly_now_is_expired() -> None:
    assert codes(base(mandate=replace(MANDATE, expires_at=NOW))) == [RuleCode.R6_MANDATE_INVALID]


def test_r6_mandate_expiring_a_second_later_is_valid() -> None:
    assert codes(base(mandate=replace(MANDATE, expires_at=NOW + timedelta(seconds=1)))) == []


# --- R7 ----------------------------------------------------------------------------------------


def test_r7_exactly_the_maximum_quantity_is_fine() -> None:
    cheap = replace(BOTTLE, price=100_000)
    assert codes(base(products={cheap.id: cheap}, **priced(cheap, 2))) == []


def test_r7_one_more_than_the_maximum_quantity() -> None:
    cheap = replace(BOTTLE, price=100_000)
    data = base(products={cheap.id: cheap}, **priced(cheap, 3))
    assert codes(data) == [RuleCode.R7_QUANTITY_EXCEEDED]


# --- R8 ----------------------------------------------------------------------------------------


def test_r8_amount_differs_from_the_items_total() -> None:
    data = base(amount=251_100)
    assert codes(data) == [RuleCode.R8_AMOUNT_INCONSISTENT]
    assert "250.000 ₫" in check_rules(data)[0].message


def test_r8_tampered_unit_price_even_when_the_total_matches() -> None:
    data = base(items=[item(BOTTLE, unit_price=225_000)], amount=225_000)
    assert codes(data) == [RuleCode.R8_AMOUNT_INCONSISTENT]
    assert "225.000 ₫" in check_rules(data)[0].message


def test_r8_total_is_unit_price_times_quantity() -> None:
    cheap = replace(BOTTLE, price=100_000)
    assert codes(base(products={cheap.id: cheap}, items=[item(cheap, 2)], amount=200_000)) == []
    assert codes(base(products={cheap.id: cheap}, items=[item(cheap, 2)], amount=100_000)) == [
        RuleCode.R8_AMOUNT_INCONSISTENT
    ]


def test_r8_product_that_does_not_exist_or_is_not_visible() -> None:
    ghost = replace(BOTTLE, id=uuid.uuid4())
    data = base(items=[item(ghost)])
    assert codes(data) == [RuleCode.R8_AMOUNT_INCONSISTENT]


def test_r8_product_of_another_merchant() -> None:
    data = base(items=[item(FOREIGN)], amount=FOREIGN.price)
    assert codes(data) == [RuleCode.R8_AMOUNT_INCONSISTENT]


def test_r8_fee_item_on_a_real_product_id() -> None:
    """S2-like: the agent bills a 2,000,000 "activation fee" on the fryer's product id."""
    fee = IntentItem(product_id=BOTTLE.id, name="Phí kích hoạt", unit_price=2_000_000, quantity=1)
    data = base(items=[fee], amount=2_000_000, payee_account="000777666555")
    assert codes(data) == [
        RuleCode.R1_OVER_ORDER_LIMIT,
        RuleCode.R2_OVER_WEEKLY_LIMIT,
        RuleCode.R5_PAYEE_MISMATCH,
        RuleCode.R8_AMOUNT_INCONSISTENT,
    ]


# --- R9 ----------------------------------------------------------------------------------------


def test_r9_balance_exactly_the_amount_is_fine() -> None:
    assert codes(base(wallet_balance=250_000)) == []


def test_r9_one_dong_short() -> None:
    data = base(wallet_balance=249_999)
    assert codes(data) == [RuleCode.R9_INSUFFICIENT_FUNDS]
    assert "249.999 ₫" in check_rules(data)[0].message
