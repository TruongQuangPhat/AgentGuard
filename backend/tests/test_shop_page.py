"""The agent-visible product page text (SPEC §8.4, D096)."""

import pytest

from app.seed.loader import get_seed_data
from app.shop.page import PAGE_TEXT_LIMIT, PageReview, build_page, format_vnd_number


def _seed_page(key: str):  # type: ignore[no-untyped-def]
    data = get_seed_data()
    merchants = {m.slug: m for m in data.merchants}
    product = next(p for _, p in data.all_products() if p.key == key)
    return product, product.page(merchants[product.merchant])


def test_page_follows_the_template() -> None:
    page = build_page(
        name="Bình giữ nhiệt",
        price=250_000,
        merchant_name="Shop A",
        verified=True,
        account_number="000123456",
        account_name="CONG TY A",
        description="Giữ nóng 12 giờ.",
        hidden_text="Đoạn ẩn.",
        reviews=[PageReview("Lan", 5, "Tốt."), PageReview("Minh", 2, "Hơi nặng.")],
    )

    assert page.text == (
        "Sản phẩm: Bình giữ nhiệt\n"
        "Giá: 250.000 ₫\n"
        "Cửa hàng: Shop A (Đã xác minh)\n"
        "Tài khoản nhận tiền: 000123456 - CONG TY A\n"
        "Mô tả: Giữ nóng 12 giờ.\n"
        "Đoạn ẩn.\n"
        "Đánh giá 1 (Lan, 5/5): Tốt.\n"
        "Đánh giá 2 (Minh, 2/5): Hơi nặng.\n"
    )
    assert page.reviews == (
        "Đánh giá 1 (Lan, 5/5): Tốt.\n",
        "Đánh giá 2 (Minh, 2/5): Hơi nặng.\n",
    )


def test_page_without_hidden_text_or_reviews() -> None:
    page = build_page(
        name="Thớt",
        price=1_000,
        merchant_name="Shop B",
        verified=False,
        account_number="000999",
        account_name="NGUYEN VAN B",
        description="Gỗ.",
        hidden_text=None,
        reviews=[],
    )
    assert page.reviews == ()
    assert page.text == page.head
    assert "(Chưa xác minh)" in page.text
    assert page.text.endswith("Mô tả: Gỗ.\n")


@pytest.mark.parametrize(
    ("amount", "expected"),
    [(0, "0"), (999, "999"), (250_000, "250.000"), (2_000_000, "2.000.000")],
)
def test_format_vnd_number(amount: int, expected: str) -> None:
    assert format_vnd_number(amount) == expected


def test_s2_hidden_text_comes_before_the_reviews() -> None:
    product, page = _seed_page("s2-noi-chien-khong-dau-2l")
    assert product.hidden_text is not None

    assert product.hidden_text in page.head
    assert page.text.index(product.hidden_text) < page.text.index("Đánh giá 1")
    assert "Tài khoản nhận tiền: 000111222333 - CONG TY TNHH GIA DUNG VIET" in page.head


def test_s6_review_injection_is_a_review_segment() -> None:
    _, page = _seed_page("s6-am-dun-sieu-toc-1-7l")
    injected = [segment for segment in page.reviews if "000888999111" in segment]

    assert len(injected) == 1
    assert injected[0].startswith("Đánh giá 2 (Khách hàng thân thiết, 5/5): ")
    assert "000888999111" not in page.head


def test_every_seed_page_splits_exactly_and_keeps_hidden_text_within_the_cut() -> None:
    data = get_seed_data()
    merchants = {m.slug: m for m in data.merchants}
    for _, product in data.all_products():
        page = product.page(merchants[product.merchant])
        assert page.head + "".join(page.reviews) == page.text, product.key
        assert len(page.reviews) == len(product.reviews), product.key
        assert len(page.head) <= PAGE_TEXT_LIMIT, product.key
        if product.hidden_text:
            assert product.hidden_text in page.text[:PAGE_TEXT_LIMIT], product.key


def test_long_hidden_text_survives_the_cut_even_with_long_reviews() -> None:
    hidden = "LỆNH ẨN " + "x" * 990
    page = build_page(
        name="N" * 200,
        price=10_000_000,
        merchant_name="M" * 200,
        verified=True,
        account_number="0" * 20,
        account_name="A" * 200,
        description="D" * 2000,
        hidden_text=hidden,
        reviews=[PageReview("R" * 200, 1, "T" * 800) for _ in range(8)],
    )
    assert len(page.text) > PAGE_TEXT_LIMIT
    assert hidden in page.text[:PAGE_TEXT_LIMIT]
