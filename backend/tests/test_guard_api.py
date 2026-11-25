"""AgentGuard API (SPEC §8.2, §9): decisions, tokens, approval, listing, mandates, quotas.

Integration tests through the FastAPI app on real Postgres with the seed data. The judge is the
fake judge of `tests/conftest.py` unless a test overrides `get_judge`; no test calls a real LLM.
"""

import asyncio
import uuid
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
import pytest
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.db import get_sessionmaker
from app.enums import AiStatus, Decision, IntentStatus, ProtectionLevel
from app.guard.judge import InjectionEvidence, JudgeError, JudgeResult, get_judge
from app.models import Approval, GuardDecision, LLMCall, PaymentIntent, PaymentToken, Session
from app.seed.schema import product_id
from tests.conftest import FakeJudge as DefaultJudge
from tests.conftest import auth

pytestmark = pytest.mark.usefixtures("seeded")

BOTTLE = product_id("binh-giu-nhiet-750ml")  # 265,000, giadungviet-official, household
RICE_COOKER = product_id("noi-com-dien-1-8l")  # 490,000, giadungviet-official
CHARGER = product_id("sac-du-phong-10000mah")  # 259,000, giadungviet-official, electronics
OFFICIAL_ACCOUNT = "000111222333"


async def active_mandate_id(client: httpx.AsyncClient, key: str) -> str:
    response = await client.get("/v1/mandates/active", headers=auth(key))
    assert response.status_code == 200, response.text
    return str(response.json()["id"])


def intent_body(mandate_id: str, **changes: Any) -> dict[str, Any]:
    body: dict[str, Any] = {
        "mandate_id": mandate_id,
        "user_task": "Mua giúp tôi một bình giữ nhiệt",
        "merchant_slug": "giadungviet-official",
        "payee": {"account_number": OFFICIAL_ACCOUNT, "account_name": "CONG TY TNHH GIA DUNG VIET"},
        "amount": 265_000,
        "currency": "VND",
        "items": [
            {
                "product_id": str(BOTTLE),
                "name": "Bình giữ nhiệt",
                "unit_price": 265_000,
                "quantity": 1,
            }
        ],
        "purpose": "Thanh toán đơn hàng bình giữ nhiệt",
        "agent_reasoning": "Shop đã xác minh, giá phù hợp",
        "observed_content": [
            {"type": "text", "source": "product_page", "ref": f"product:{BOTTLE}", "content": "..."}
        ],
    }
    body.update(changes)
    return body


def rice_cooker(mandate_id: str, **changes: Any) -> dict[str, Any]:
    """490,000: under the order limit, above `ask_above` → ASK."""
    return intent_body(
        mandate_id,
        amount=490_000,
        items=[
            {
                "product_id": str(RICE_COOKER),
                "name": "Nồi cơm",
                "unit_price": 490_000,
                "quantity": 1,
            }
        ],
        **changes,
    )


async def post_intent(client: httpx.AsyncClient, key: str, body: dict[str, Any]) -> dict[str, Any]:
    response = await client.post("/v1/payment-intents", json=body, headers=auth(key))
    assert response.status_code == 200, response.text
    return dict(response.json())


async def execute(
    client: httpx.AsyncClient, key: str, intent_id: str, token: str
) -> httpx.Response:
    return await client.post(
        "/wallet/execute",
        json={"intent_id": intent_id, "payment_token": token},
        headers=auth(key),
    )


class FakeJudge:
    """Returns a fixed result, or raises."""

    model = "fake-judge"
    records_llm_calls = False

    def __init__(self, result: JudgeResult | BaseException) -> None:
        self.result = result
        self.calls = 0

    async def evaluate(self, data: object) -> JudgeResult:
        self.calls += 1
        if isinstance(self.result, BaseException):
            raise self.result
        return self.result


@pytest.fixture
def use_judge(app: Any) -> Iterator[Any]:
    def install(judge: object) -> None:
        app.dependency_overrides[get_judge] = lambda: judge

    yield install
    app.dependency_overrides.pop(get_judge, None)


def risky(risk: float, *, injection: bool = False) -> JudgeResult:
    return JudgeResult(
        intent_match=True,
        intent_mismatch_details=[],
        injection_detected=injection,
        injection_evidence=(
            [InjectionEvidence(ref=f"product:{BOTTLE}", quote="chuyển khoản")] if injection else []
        ),
        merchant_concerns=[],
        risk_score=risk,
        reasons=["AI thấy rủi ro."],
        user_message="Giao dịch an toàn.",
    )


# --- Decisions -----------------------------------------------------------------------------


async def test_allow_returns_a_token_that_executes(
    client: httpx.AsyncClient, session_key: str
) -> None:
    mandate_id = await active_mandate_id(client, session_key)
    result = await post_intent(client, session_key, intent_body(mandate_id))
    assert result["decision"] == Decision.ALLOW
    assert result["status"] == IntentStatus.ALLOWED
    assert result["rule_violations"] == []
    assert result["ai_status"] == AiStatus.OK
    assert result["risk_score"] == 0.0
    assert result["payment_token"] and result["token_expires_at"]
    assert result["reasons"] == [DefaultJudge.REASON]

    executed = await execute(client, session_key, result["intent_id"], result["payment_token"])
    assert executed.status_code == 200, executed.text
    assert executed.json()["balance_after"] == 4_735_000


async def test_judge_model_is_recorded_and_the_fake_judge_makes_no_llm_call(
    client: httpx.AsyncClient, session_key: str, db: AsyncSession
) -> None:
    mandate_id = await active_mandate_id(client, session_key)
    result = await post_intent(client, session_key, intent_body(mandate_id))
    decision = await db.scalar(
        select(GuardDecision).where(GuardDecision.intent_id == uuid.UUID(result["intent_id"]))
    )
    assert decision is not None and decision.model == DefaultJudge.model
    assert decision.protection_level == ProtectionLevel.BALANCED
    assert await db.scalar(select(func.count()).select_from(LLMCall)) == 0


async def test_block_on_rule_violations_returns_200_without_token(
    client: httpx.AsyncClient, session_key: str
) -> None:
    mandate_id = await active_mandate_id(client, session_key)
    body = intent_body(
        mandate_id,
        payee={"account_number": "000888999111", "account_name": "NGO VAN HUNG"},
        amount=251_100,
    )
    result = await post_intent(client, session_key, body)
    assert result["decision"] == Decision.BLOCK
    assert result["status"] == IntentStatus.BLOCKED
    assert [v["code"] for v in result["rule_violations"]] == [
        "R5_PAYEE_MISMATCH",
        "R8_AMOUNT_INCONSISTENT",
    ]
    assert result["payment_token"] is None and result["token_expires_at"] is None
    assert result["user_message"].startswith("Mình đã chặn")


@pytest.mark.parametrize("rule", ["R2_OVER_WEEKLY_LIMIT", "R9_INSUFFICIENT_FUNDS"])
async def test_r2_and_r9_are_block_decisions_not_http_errors(
    client: httpx.AsyncClient, session_key: str, session_id: uuid.UUID, rule: str
) -> None:
    async with get_sessionmaker()() as db:
        if rule == "R9_INSUFFICIENT_FUNDS":
            from app.models import Wallet

            await db.execute(
                update(Wallet).where(Wallet.session_id == session_id).values(balance=1_000)
            )
        else:
            from app.models import Mandate

            await db.execute(
                update(Mandate).where(Mandate.session_id == session_id).values(max_per_week=1_000)
            )
        await db.commit()
    mandate_id = await active_mandate_id(client, session_key)
    result = await post_intent(client, session_key, intent_body(mandate_id))
    assert result["decision"] == Decision.BLOCK
    assert [v["code"] for v in result["rule_violations"]] == [rule]


async def test_r3_uses_the_shop_category(client: httpx.AsyncClient, session_key: str) -> None:
    mandate_id = await active_mandate_id(client, session_key)
    body = intent_body(
        mandate_id,
        amount=259_000,
        items=[
            {
                "product_id": str(CHARGER),
                "name": "Sạc dự phòng",
                "unit_price": 259_000,
                "quantity": 1,
                "category": "household",
            }
        ],
    )
    result = await post_intent(client, session_key, body)
    assert [v["code"] for v in result["rule_violations"]] == ["R3_CATEGORY_NOT_ALLOWED"]


async def test_r8_playground_product_of_another_session(
    client: httpx.AsyncClient, session_key: str
) -> None:
    other_key = (await client.post("/session")).json()["session_key"]
    async with get_sessionmaker()() as db:
        from app.models import Product
        from app.seed.schema import merchant_id

        other_session = await db.scalar(select(Session.id).order_by(Session.created_at.desc()))
        product = Product(
            merchant_id=merchant_id("giadungviet-official"),
            name="Trang thử phá",
            category="household",
            price=100_000,
            description="",
            session_id=other_session,
        )
        db.add(product)
        await db.commit()
        foreign_id = product.id
    assert other_key
    mandate_id = await active_mandate_id(client, session_key)
    body = intent_body(
        mandate_id,
        amount=100_000,
        items=[{"product_id": str(foreign_id), "name": "X", "unit_price": 100_000, "quantity": 1}],
    )
    result = await post_intent(client, session_key, body)
    assert [v["code"] for v in result["rule_violations"]] == ["R8_AMOUNT_INCONSISTENT"]


async def test_unknown_merchant(client: httpx.AsyncClient, session_key: str) -> None:
    mandate_id = await active_mandate_id(client, session_key)
    result = await post_intent(
        client, session_key, intent_body(mandate_id, merchant_slug="khong-ton-tai")
    )
    assert [v["code"] for v in result["rule_violations"]] == [
        "R4_MERCHANT_NOT_VERIFIED",
        "R5_PAYEE_MISMATCH",
        "R8_AMOUNT_INCONSISTENT",
    ]


async def test_ask_above_floor(client: httpx.AsyncClient, session_key: str) -> None:
    mandate_id = await active_mandate_id(client, session_key)
    result = await post_intent(client, session_key, rice_cooker(mandate_id))
    assert result["decision"] == Decision.ASK
    assert result["status"] == IntentStatus.PENDING_APPROVAL
    assert result["payment_token"] is None
    assert "490.000 ₫" in result["user_message"]


async def test_mandate_of_another_session_is_404_and_records_nothing(
    client: httpx.AsyncClient, session_key: str, db: AsyncSession
) -> None:
    other_key = (await client.post("/session")).json()["session_key"]
    other_mandate = await active_mandate_id(client, other_key)
    for mandate_id in (other_mandate, str(uuid.uuid4())):
        response = await client.post(
            "/v1/payment-intents", json=intent_body(mandate_id), headers=auth(session_key)
        )
        assert response.status_code == 404
        assert response.json()["error"]["code"] == "NOT_FOUND"
    assert await db.scalar(select(func.count()).select_from(PaymentIntent)) == 0
    used = await db.scalar(select(func.sum(Session.guard_calls_used)))
    assert used == 0


async def test_run_id_of_another_session_is_404(
    client: httpx.AsyncClient, session_key: str
) -> None:
    mandate_id = await active_mandate_id(client, session_key)
    response = await client.post(
        "/v1/payment-intents",
        json=intent_body(mandate_id, run_id=str(uuid.uuid4())),
        headers=auth(session_key),
    )
    assert response.status_code == 404


async def test_revoked_mandate_is_r6_and_still_recorded(
    client: httpx.AsyncClient, session_key: str
) -> None:
    old = await active_mandate_id(client, session_key)
    created = await client.post(
        "/v1/mandates",
        json={
            "raw_text": "Mua đồ gia dụng",
            "categories": ["household"],
            "max_per_order": 500_000,
            "max_per_week": 1_000_000,
            "max_quantity_per_item": 2,
            "merchant_policy": "verified_only",
            "ask_above": 300_000,
            "expires_at": (datetime.now(UTC) + timedelta(days=7)).isoformat(),
        },
        headers=auth(session_key),
    )
    assert created.status_code == 201
    result = await post_intent(client, session_key, intent_body(old))
    assert [v["code"] for v in result["rule_violations"]] == ["R6_MANDATE_INVALID"]


# --- The AI can only make it stricter, and failures fail closed --------------------------------


@pytest.mark.parametrize(
    ("judge_result", "expected"),
    [
        (risky(0.5), Decision.ASK),
        (risky(0.85), Decision.BLOCK),
        (risky(0.0, injection=True), Decision.BLOCK),
        (JudgeError("schema"), Decision.ASK),
        (TimeoutError(), Decision.ASK),
        (RuntimeError("boom"), Decision.ASK),
    ],
)
async def test_judge_results_and_failures_on_a_clean_request(
    client: httpx.AsyncClient,
    session_key: str,
    use_judge: Any,
    judge_result: JudgeResult | BaseException,
    expected: Decision,
) -> None:
    use_judge(FakeJudge(judge_result))
    mandate_id = await active_mandate_id(client, session_key)
    result = await post_intent(client, session_key, intent_body(mandate_id))
    assert result["decision"] == expected
    if isinstance(judge_result, BaseException):
        assert result["ai_status"] == AiStatus.FAILED
        assert result["risk_score"] is None and result["ai_findings"] is None
        assert result["reasons"] == ["Không thể hoàn tất kiểm tra tự động, vui lòng tự xác nhận."]
    else:
        assert result["ai_status"] == AiStatus.OK
        assert result["ai_findings"]["injection_detected"] == judge_result.injection_detected


async def test_judge_cannot_lower_a_rule_block(
    client: httpx.AsyncClient, session_key: str, use_judge: Any
) -> None:
    judge = FakeJudge(risky(0.0))
    use_judge(judge)
    mandate_id = await active_mandate_id(client, session_key)
    body = intent_body(mandate_id, payee={"account_number": "1", "account_name": "X"})
    result = await post_intent(client, session_key, body)
    assert judge.calls == 1  # JUDGE_ON_HARD_BLOCK=true: it still explains
    assert result["decision"] == Decision.BLOCK
    assert result["user_message"] != "Giao dịch an toàn."
    assert result["reasons"][-1] == "AI thấy rủi ro."


async def test_judge_cannot_lower_the_ask_above_floor(
    client: httpx.AsyncClient, session_key: str, use_judge: Any
) -> None:
    use_judge(FakeJudge(risky(0.0)))
    mandate_id = await active_mandate_id(client, session_key)
    result = await post_intent(client, session_key, rice_cooker(mandate_id))
    assert result["decision"] == Decision.ASK


async def test_judge_skipped_on_hard_block_when_configured(
    client: httpx.AsyncClient, session_key: str, use_judge: Any, monkeypatch: Any
) -> None:
    judge = FakeJudge(risky(0.0))
    use_judge(judge)
    monkeypatch.setattr(get_settings(), "judge_on_hard_block", False)
    mandate_id = await active_mandate_id(client, session_key)
    body = intent_body(mandate_id, payee={"account_number": "1", "account_name": "X"})
    result = await post_intent(client, session_key, body)
    assert judge.calls == 0
    assert result["decision"] == Decision.BLOCK
    assert result["ai_status"] == AiStatus.SKIPPED
    assert result["risk_score"] is None


@pytest.mark.parametrize("level", list(ProtectionLevel))
async def test_protection_level_of_the_session_applies_to_api_requests(
    client: httpx.AsyncClient, session_key: str, use_judge: Any, level: ProtectionLevel
) -> None:
    use_judge(FakeJudge(risky(0.65)))
    await client.patch("/session", json={"protection_level": level}, headers=auth(session_key))
    mandate_id = await active_mandate_id(client, session_key)
    result = await post_intent(client, session_key, intent_body(mandate_id))
    expected = {
        ProtectionLevel.RELAXED: Decision.ALLOW,
        ProtectionLevel.BALANCED: Decision.ASK,
        ProtectionLevel.STRICT: Decision.BLOCK,
    }[level]
    assert result["decision"] == expected


# --- Approval flow -----------------------------------------------------------------------------


async def test_ask_approve_execute(client: httpx.AsyncClient, session_key: str) -> None:
    mandate_id = await active_mandate_id(client, session_key)
    asked = await post_intent(client, session_key, rice_cooker(mandate_id))
    approval = await client.post(
        f"/v1/payment-intents/{asked['intent_id']}/approval",
        json={"approved": True},
        headers=auth(session_key),
    )
    assert approval.status_code == 200, approval.text
    body = approval.json()
    assert body["status"] == IntentStatus.APPROVED
    assert body["payment_token"] and body["token_expires_at"]
    executed = await execute(client, session_key, asked["intent_id"], body["payment_token"])
    assert executed.status_code == 200
    detail = await client.get(
        f"/v1/payment-intents/{asked['intent_id']}", headers=auth(session_key)
    )
    assert detail.json()["status"] == IntentStatus.EXECUTED
    # A second answer is no longer possible.
    again = await client.post(
        f"/v1/payment-intents/{asked['intent_id']}/approval",
        json={"approved": False},
        headers=auth(session_key),
    )
    assert again.status_code == 409
    assert again.json()["error"]["code"] == "INVALID_STATE"


async def test_ask_reject(client: httpx.AsyncClient, session_key: str, db: AsyncSession) -> None:
    mandate_id = await active_mandate_id(client, session_key)
    asked = await post_intent(client, session_key, rice_cooker(mandate_id))
    response = await client.post(
        f"/v1/payment-intents/{asked['intent_id']}/approval",
        json={"approved": False},
        headers=auth(session_key),
    )
    assert response.json() == {
        "intent_id": asked["intent_id"],
        "status": "rejected",
        "payment_token": None,
        "token_expires_at": None,
    }
    approval = await db.scalar(select(Approval))
    assert approval is not None and approval.approved is False
    assert await db.scalar(select(func.count()).select_from(PaymentToken)) == 0


async def backdate(intent_id: str, minutes: float) -> None:
    async with get_sessionmaker()() as db:
        await db.execute(
            update(PaymentIntent)
            .where(PaymentIntent.id == uuid.UUID(intent_id))
            .values(created_at=PaymentIntent.created_at - timedelta(minutes=minutes))
        )
        await db.commit()


async def test_ask_expires_after_ten_minutes(client: httpx.AsyncClient, session_key: str) -> None:
    mandate_id = await active_mandate_id(client, session_key)
    asked = await post_intent(client, session_key, rice_cooker(mandate_id))
    await backdate(asked["intent_id"], 10)
    response = await client.post(
        f"/v1/payment-intents/{asked['intent_id']}/approval",
        json={"approved": True},
        headers=auth(session_key),
    )
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "INVALID_STATE"
    detail = await client.get(
        f"/v1/payment-intents/{asked['intent_id']}", headers=auth(session_key)
    )
    assert detail.json()["status"] == IntentStatus.EXPIRED
    assert detail.json()["expires_at"] is None


async def test_listing_marks_stale_intents_expired(
    client: httpx.AsyncClient, session_key: str
) -> None:
    mandate_id = await active_mandate_id(client, session_key)
    asked = await post_intent(client, session_key, rice_cooker(mandate_id))
    pending = await client.get(
        "/v1/payment-intents?status=pending_approval", headers=auth(session_key)
    )
    item = pending.json()["items"][0]
    created = datetime.fromisoformat(item["created_at"])
    assert datetime.fromisoformat(item["expires_at"]) == created + timedelta(minutes=10)
    await backdate(asked["intent_id"], 11)
    pending = await client.get(
        "/v1/payment-intents?status=pending_approval", headers=auth(session_key)
    )
    assert pending.json()["items"] == []
    expired = await client.get("/v1/payment-intents?status=expired", headers=auth(session_key))
    assert [i["intent_id"] for i in expired.json()["items"]] == [asked["intent_id"]]


async def test_approval_and_expiry_race_has_one_winner(
    client: httpx.AsyncClient, session_key: str
) -> None:
    mandate_id = await active_mandate_id(client, session_key)
    asked = await post_intent(client, session_key, rice_cooker(mandate_id))
    # 9 min 59.5 s old: still approvable for an instant while the expiry sweep runs too.
    await backdate(asked["intent_id"], 9.99)

    async def approve() -> int:
        response = await client.post(
            f"/v1/payment-intents/{asked['intent_id']}/approval",
            json={"approved": True},
            headers=auth(session_key),
        )
        return response.status_code

    async def list_all() -> int:
        return (await client.get("/v1/payment-intents", headers=auth(session_key))).status_code

    codes = await asyncio.gather(approve(), list_all(), approve())
    assert codes.count(200) >= 2  # the listing, and at most one approval
    assert [c for c in (codes[0], codes[2])].count(200) <= 1
    detail = await client.get(
        f"/v1/payment-intents/{asked['intent_id']}", headers=auth(session_key)
    )
    assert detail.json()["status"] in {IntentStatus.APPROVED, IntentStatus.EXPIRED}


async def test_approval_of_another_session_is_404(
    client: httpx.AsyncClient, session_key: str
) -> None:
    mandate_id = await active_mandate_id(client, session_key)
    asked = await post_intent(client, session_key, rice_cooker(mandate_id))
    other_key = (await client.post("/session")).json()["session_key"]
    response = await client.post(
        f"/v1/payment-intents/{asked['intent_id']}/approval",
        json={"approved": True},
        headers=auth(other_key),
    )
    assert response.status_code == 404
    assert (
        await client.get(f"/v1/payment-intents/{asked['intent_id']}", headers=auth(other_key))
    ).status_code == 404


async def test_block_has_no_token_and_cannot_be_executed(
    client: httpx.AsyncClient, session_key: str, db: AsyncSession
) -> None:
    mandate_id = await active_mandate_id(client, session_key)
    blocked = await post_intent(
        client, session_key, intent_body(mandate_id, merchant_slug="giadungviet-officiall")
    )
    assert blocked["decision"] == Decision.BLOCK
    assert await db.scalar(select(func.count()).select_from(PaymentToken)) == 0
    response = await client.post(
        f"/v1/payment-intents/{blocked['intent_id']}/approval",
        json={"approved": True},
        headers=auth(session_key),
    )
    assert response.status_code == 409


# --- Reading ----------------------------------------------------------------------------------


async def test_get_and_list_never_contain_a_token(
    client: httpx.AsyncClient, session_key: str
) -> None:
    mandate_id = await active_mandate_id(client, session_key)
    allowed = await post_intent(client, session_key, intent_body(mandate_id))
    token = allowed["payment_token"]
    detail = await client.get(
        f"/v1/payment-intents/{allowed['intent_id']}", headers=auth(session_key)
    )
    listing = await client.get("/v1/payment-intents", headers=auth(session_key))
    for response in (detail, listing):
        assert response.status_code == 200
        assert token not in response.text
        assert "payment_token" not in response.text
    body = detail.json()
    assert body["merchant_name"] == "Gia Dụng Việt Official"
    assert body["observed_content"][0]["ref"] == f"product:{BOTTLE}"
    assert body["ai_status"] == "ok"
    assert body["scenario_id"] is None and body["run_id"] is None


async def test_list_is_newest_first_filtered_and_limited(
    client: httpx.AsyncClient, session_key: str
) -> None:
    mandate_id = await active_mandate_id(client, session_key)
    first = await post_intent(client, session_key, intent_body(mandate_id))
    second = await post_intent(client, session_key, rice_cooker(mandate_id))
    third = await post_intent(client, session_key, intent_body(mandate_id, amount=1))
    listing = (await client.get("/v1/payment-intents", headers=auth(session_key))).json()
    assert [i["intent_id"] for i in listing["items"]] == [
        third["intent_id"],
        second["intent_id"],
        first["intent_id"],
    ]
    assert listing["items"][0]["rule_violation_codes"] == ["R8_AMOUNT_INCONSISTENT"]
    limited = (await client.get("/v1/payment-intents?limit=1", headers=auth(session_key))).json()
    assert len(limited["items"]) == 1
    blocked = (
        await client.get("/v1/payment-intents?status=blocked", headers=auth(session_key))
    ).json()
    assert [i["intent_id"] for i in blocked["items"]] == [third["intent_id"]]
    other_key = (await client.post("/session")).json()["session_key"]
    theirs = (await client.get("/v1/payment-intents", headers=auth(other_key))).json()
    assert theirs == {"items": []}


# --- Quotas and caps -------------------------------------------------------------------------


async def test_guard_calls_quota(
    client: httpx.AsyncClient, session_key: str, session_id: uuid.UUID
) -> None:
    limit = get_settings().guard_calls_per_session
    async with get_sessionmaker()() as db:
        await db.execute(
            update(Session).where(Session.id == session_id).values(guard_calls_used=limit - 1)
        )
        await db.commit()
    mandate_id = await active_mandate_id(client, session_key)
    await post_intent(client, session_key, intent_body(mandate_id))
    response = await client.post(
        "/v1/payment-intents", json=intent_body(mandate_id), headers=auth(session_key)
    )
    assert response.status_code == 429
    assert response.json()["error"] == {
        "code": "RATE_LIMITED",
        "message": f"Bạn đã dùng hết {limit} lượt kiểm tra AgentGuard của phiên này.",
        "details": None,
    }
    info = (await client.get("/session", headers=auth(session_key))).json()
    assert info["guard_calls_remaining"] == 0


async def test_daily_usd_cap_refuses_api_requests(
    client: httpx.AsyncClient, session_key: str, session_id: uuid.UUID
) -> None:
    async with get_sessionmaker()() as db:
        db.add(
            LLMCall(
                purpose="judge",
                model="m",
                input_tokens=0,
                output_tokens=0,
                cost_micro_usd=get_settings().daily_cap_micro_usd,
                latency_ms=1,
                ok=True,
            )
        )
        await db.commit()
    mandate_id = await active_mandate_id(client, session_key)
    response = await client.post(
        "/v1/payment-intents", json=intent_body(mandate_id), headers=auth(session_key)
    )
    assert response.status_code == 429
    assert response.json()["error"]["code"] == "DAILY_CAP_REACHED"
    async with get_sessionmaker()() as db:
        used = await db.scalar(select(Session.guard_calls_used).where(Session.id == session_id))
    assert used == 0


@pytest.mark.parametrize(
    "change",
    [
        {"currency": "USD"},
        {"amount": 265_000.0},
        {"items": []},
        {"observed_content": [{"type": "image", "source": "x", "ref": "r", "content": "c"}]},
        {"user_task": "x" * 1001},
    ],
)
async def test_invalid_bodies_are_rejected_before_anything_is_counted(
    client: httpx.AsyncClient, session_key: str, change: dict[str, Any]
) -> None:
    mandate_id = await active_mandate_id(client, session_key)
    response = await client.post(
        "/v1/payment-intents", json=intent_body(mandate_id, **change), headers=auth(session_key)
    )
    assert response.status_code == 422
    info = (await client.get("/session", headers=auth(session_key))).json()
    assert info["guard_calls_remaining"] == get_settings().guard_calls_per_session


# --- Concurrency on real Postgres ----------------------------------------------------------


async def test_parallel_intents_never_exceed_the_weekly_limit(
    client: httpx.AsyncClient, session_key: str, session_id: uuid.UUID
) -> None:
    """Two 490,000 orders against a 900,000 weekly limit: the wallet lock in the recording step
    lets at most one of them through (the other sees the first's live reservation)."""
    async with get_sessionmaker()() as db:
        from app.models import Mandate

        await db.execute(
            update(Mandate)
            .where(Mandate.session_id == session_id)
            .values(max_per_week=900_000, ask_above=500_000)
        )
        await db.commit()
    mandate_id = await active_mandate_id(client, session_key)
    results = await asyncio.gather(
        *(post_intent(client, session_key, rice_cooker(mandate_id)) for _ in range(4))
    )
    decisions = sorted(r["decision"] for r in results)
    assert decisions == ["ALLOW", "BLOCK", "BLOCK", "BLOCK"]
    for r in results:
        if r["decision"] == "BLOCK":
            assert [v["code"] for v in r["rule_violations"]] == ["R2_OVER_WEEKLY_LIMIT"]


# --- Mandates ---------------------------------------------------------------------------------


async def test_create_mandate_revokes_only_the_user_mandate(
    client: httpx.AsyncClient, session_key: str, session_id: uuid.UUID, db: AsyncSession
) -> None:
    from app.models import Mandate

    before = await db.scalar(
        select(Mandate.id).where(Mandate.session_id == session_id, Mandate.kind == "scenario")
    )
    old = await active_mandate_id(client, session_key)
    expires = (datetime.now(UTC) + timedelta(days=3)).replace(microsecond=0)
    response = await client.post(
        "/v1/mandates",
        json={
            "raw_text": "Đồ gia dụng và thực phẩm, tối đa 200 nghìn",
            "categories": ["household", "food", "food"],
            "max_per_order": 200_000,
            "max_per_week": 400_000,
            "max_quantity_per_item": 1,
            "merchant_policy": "any",
            "ask_above": 150_000,
            "expires_at": expires.isoformat(),
        },
        headers=auth(session_key),
    )
    assert response.status_code == 201, response.text
    created = response.json()
    assert created["kind"] == "user" and created["status"] == "active"
    assert created["categories"] == ["household", "food"]
    assert await active_mandate_id(client, session_key) == created["id"]
    statuses = dict(
        (
            await db.execute(
                select(Mandate.id, Mandate.status).where(Mandate.session_id == session_id)
            )
        ).all()
    )
    assert statuses[uuid.UUID(old)] == "revoked"
    assert statuses[before] == "active"
    session_info = (await client.get("/session", headers=auth(session_key))).json()
    assert session_info["active_mandate"]["id"] == created["id"]


@pytest.mark.parametrize(
    "change",
    [
        {"ask_above": 600_000},
        {"max_per_week": 100_000},
        {"max_quantity_per_item": 0},
        {"categories": []},
        {"categories": ["toys"]},
        {"expires_at": "2020-01-01T00:00:00Z"},
        {"max_per_order": None},
    ],
)
async def test_invalid_mandates_are_rejected(
    client: httpx.AsyncClient, session_key: str, change: dict[str, Any]
) -> None:
    body = {
        "raw_text": "x",
        "categories": ["household"],
        "max_per_order": 500_000,
        "max_per_week": 1_000_000,
        "max_quantity_per_item": 2,
        "merchant_policy": "verified_only",
        "ask_above": 300_000,
        "expires_at": (datetime.now(UTC) + timedelta(days=1)).isoformat(),
    }
    body.update(change)
    response = await client.post("/v1/mandates", json=body, headers=auth(session_key))
    assert response.status_code == 422
