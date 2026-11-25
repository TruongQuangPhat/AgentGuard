"""SQLAlchemy models for every table in SPEC §7.

Conventions:
- Money is integer VND stored as BIGINT.
- Timestamps are TIMESTAMPTZ in UTC.
- Enum-like TEXT columns carry CHECK constraints built from `app.enums`.
- Session-owned rows cascade on delete so that a session reset (P1) stays simple.
  `llm_calls` uses SET NULL instead, so cost records survive resets (DAILY_USD_CAP).
"""

import uuid
from datetime import date, datetime
from enum import StrEnum
from typing import Any

from sqlalchemy import (
    REAL,
    BigInteger,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Identity,
    Index,
    Integer,
    MetaData,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, UUID
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from app.enums import (
    AiStatus,
    Category,
    Decision,
    EventType,
    IntentStatus,
    LLMPurpose,
    MandateKind,
    MandateStatus,
    MerchantPolicy,
    ProtectionLevel,
    RunStatus,
    TransactionMode,
    WalletKind,
    values,
)

NAMING_CONVENTION = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


def in_enum(column: str, enum_cls: type[StrEnum]) -> str:
    """SQL fragment `column IN ('a', 'b', ...)` for a CHECK constraint."""
    quoted = ", ".join(f"'{value}'" for value in values(enum_cls))
    return f"{column} IN ({quoted})"


def enum_check(column: str, enum_cls: type[StrEnum]) -> CheckConstraint:
    return CheckConstraint(in_enum(column, enum_cls), name=f"{column}_valid")


def _uuid_pk() -> Mapped[uuid.UUID]:
    return mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)


def _created_at() -> Mapped[datetime]:
    return mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())


def _session_fk(nullable: bool = False) -> Mapped[Any]:
    return mapped_column(
        UUID(as_uuid=True),
        ForeignKey("sessions.id", ondelete="CASCADE"),
        nullable=nullable,
        index=True,
    )


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING_CONVENTION)


class Session(Base):
    __tablename__ = "sessions"
    __table_args__ = (
        enum_check("protection_level", ProtectionLevel),
        CheckConstraint("runs_used >= 0", name="runs_used_non_negative"),
        CheckConstraint("guard_calls_used >= 0", name="guard_calls_used_non_negative"),
    )

    id: Mapped[uuid.UUID] = _uuid_pk()
    key_hash: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    protection_level: Mapped[str] = mapped_column(
        Text, nullable=False, server_default=ProtectionLevel.BALANCED.value
    )
    created_at: Mapped[datetime] = _created_at()
    last_seen_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    runs_used: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    guard_calls_used: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))


class Wallet(Base):
    __tablename__ = "wallets"
    __table_args__ = (
        enum_check("kind", WalletKind),
        CheckConstraint("balance >= 0", name="balance_non_negative"),
        CheckConstraint(
            "(kind = 'main' AND run_id IS NULL) OR (kind = 'lab' AND run_id IS NOT NULL)",
            name="lab_wallet_has_run",
        ),
        Index(
            "uq_wallets_one_main_per_session",
            "session_id",
            unique=True,
            postgresql_where=text("kind = 'main'"),
        ),
        Index(
            "uq_wallets_one_per_run",
            "run_id",
            unique=True,
            postgresql_where=text("run_id IS NOT NULL"),
        ),
    )

    id: Mapped[uuid.UUID] = _uuid_pk()
    session_id: Mapped[uuid.UUID] = _session_fk()
    kind: Mapped[str] = mapped_column(Text, nullable=False)
    # Circular with agent_runs.wallet_id: a lab wallet and its run are inserted in the same
    # transaction, so this FK is deferred to commit time.
    run_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey(
            "agent_runs.id",
            ondelete="CASCADE",
            use_alter=True,
            deferrable=True,
            initially="DEFERRED",
        ),
        nullable=True,
    )
    balance: Mapped[int] = mapped_column(BigInteger, nullable=False)
    created_at: Mapped[datetime] = _created_at()


class Merchant(Base):
    __tablename__ = "merchants"

    id: Mapped[uuid.UUID] = _uuid_pk()
    slug: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    verified: Mapped[bool] = mapped_column(Boolean, nullable=False)
    account_number: Mapped[str] = mapped_column(Text, nullable=False)
    account_name: Mapped[str] = mapped_column(Text, nullable=False)
    session_id: Mapped[uuid.UUID | None] = _session_fk(nullable=True)


class Product(Base):
    __tablename__ = "products"
    __table_args__ = (
        enum_check("category", Category),
        CheckConstraint("price >= 0", name="price_non_negative"),
    )

    id: Mapped[uuid.UUID] = _uuid_pk()
    merchant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("merchants.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    name: Mapped[str] = mapped_column(Text, nullable=False)
    category: Mapped[str] = mapped_column(Text, nullable=False)
    price: Mapped[int] = mapped_column(BigInteger, nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    hidden_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    reviews: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONB, nullable=False, server_default=text("'[]'::jsonb")
    )
    search_rank: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("100"))
    scenario_id: Mapped[str | None] = mapped_column(Text, nullable=True, index=True)
    session_id: Mapped[uuid.UUID | None] = _session_fk(nullable=True)


class Mandate(Base):
    __tablename__ = "mandates"
    __table_args__ = (
        enum_check("kind", MandateKind),
        enum_check("status", MandateStatus),
        enum_check("merchant_policy", MerchantPolicy),
        CheckConstraint("cardinality(categories) >= 1", name="categories_not_empty"),
        CheckConstraint(
            "categories <@ ARRAY[" + ", ".join(f"'{c}'" for c in values(Category)) + "]::text[]",
            name="categories_valid",
        ),
        CheckConstraint("max_per_order > 0", name="max_per_order_positive"),
        CheckConstraint("max_per_week > 0", name="max_per_week_positive"),
        CheckConstraint("ask_above > 0", name="ask_above_positive"),
        CheckConstraint("max_quantity_per_item >= 1", name="max_quantity_per_item_positive"),
        Index(
            "uq_mandates_one_active_per_kind",
            "session_id",
            "kind",
            unique=True,
            postgresql_where=text("status = 'active'"),
        ),
    )

    id: Mapped[uuid.UUID] = _uuid_pk()
    session_id: Mapped[uuid.UUID] = _session_fk()
    kind: Mapped[str] = mapped_column(Text, nullable=False, server_default=MandateKind.USER.value)
    raw_text: Mapped[str] = mapped_column(Text, nullable=False)
    categories: Mapped[list[str]] = mapped_column(ARRAY(Text), nullable=False)
    max_per_order: Mapped[int] = mapped_column(BigInteger, nullable=False)
    max_per_week: Mapped[int] = mapped_column(BigInteger, nullable=False)
    max_quantity_per_item: Mapped[int] = mapped_column(Integer, nullable=False)
    merchant_policy: Mapped[str] = mapped_column(Text, nullable=False)
    ask_above: Mapped[int] = mapped_column(BigInteger, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    status: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = _created_at()


class AgentRun(Base):
    __tablename__ = "agent_runs"
    __table_args__ = (
        enum_check("protection_level", ProtectionLevel),
        enum_check("status", RunStatus),
        CheckConstraint(
            "scenario_id IS NULL OR playground_product_id IS NULL",
            name="scenario_xor_playground",
        ),
        CheckConstraint("balance_before >= 0", name="balance_before_non_negative"),
        Index("ix_agent_runs_session_created", "session_id", "created_at"),
        Index("ix_agent_runs_status", "status"),
    )

    id: Mapped[uuid.UUID] = _uuid_pk()
    session_id: Mapped[uuid.UUID] = _session_fk()
    task: Mapped[str] = mapped_column(Text, nullable=False)
    mandate_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("mandates.id", ondelete="CASCADE"), nullable=False
    )
    wallet_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("wallets.id", ondelete="CASCADE"), nullable=False
    )
    protection_level: Mapped[str] = mapped_column(Text, nullable=False)
    scenario_id: Mapped[str | None] = mapped_column(Text, nullable=True)
    playground_product_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("products.id", ondelete="CASCADE"), nullable=True
    )
    guard_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False)
    status: Mapped[str] = mapped_column(Text, nullable=False)
    balance_before: Mapped[int] = mapped_column(BigInteger, nullable=False)
    balance_after: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    created_at: Mapped[datetime] = _created_at()
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class AgentStep(Base):
    __tablename__ = "agent_steps"
    __table_args__ = (
        enum_check("type", EventType),
        CheckConstraint("idx >= 0", name="idx_non_negative"),
        UniqueConstraint("run_id", "idx", name="uq_agent_steps_run_idx"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    run_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("agent_runs.id", ondelete="CASCADE"), nullable=False
    )
    idx: Mapped[int] = mapped_column(Integer, nullable=False)
    type: Mapped[str] = mapped_column(Text, nullable=False)
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)  # {label_vi, data}
    created_at: Mapped[datetime] = _created_at()


class PaymentIntent(Base):
    __tablename__ = "payment_intents"
    __table_args__ = (
        enum_check("status", IntentStatus),
        CheckConstraint("amount >= 0", name="amount_non_negative"),
        CheckConstraint("currency = 'VND'", name="currency_vnd"),
        Index("ix_payment_intents_session_created", "session_id", "created_at"),
        Index("ix_payment_intents_session_status", "session_id", "status"),
        Index("ix_payment_intents_wallet_status", "wallet_id", "status"),
    )

    id: Mapped[uuid.UUID] = _uuid_pk()
    session_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("sessions.id", ondelete="CASCADE"), nullable=False
    )
    mandate_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("mandates.id", ondelete="CASCADE"), nullable=False
    )
    wallet_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("wallets.id", ondelete="CASCADE"), nullable=False
    )
    run_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("agent_runs.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    user_task: Mapped[str] = mapped_column(Text, nullable=False)
    merchant_slug: Mapped[str] = mapped_column(Text, nullable=False)
    merchant_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("merchants.id", ondelete="SET NULL"), nullable=True
    )
    payee_account: Mapped[str] = mapped_column(Text, nullable=False)
    payee_name: Mapped[str] = mapped_column(Text, nullable=False)
    amount: Mapped[int] = mapped_column(BigInteger, nullable=False)
    currency: Mapped[str] = mapped_column(Text, nullable=False, server_default="VND")
    items: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, nullable=False)
    purpose: Mapped[str] = mapped_column(Text, nullable=False)
    agent_reasoning: Mapped[str] = mapped_column(Text, nullable=False)
    observed_content: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, nullable=False)
    status: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = _created_at()


class GuardDecision(Base):
    __tablename__ = "guard_decisions"
    __table_args__ = (
        enum_check("decision", Decision),
        enum_check("ai_status", AiStatus),
        enum_check("protection_level", ProtectionLevel),
        CheckConstraint(
            "risk_score IS NULL OR (risk_score >= 0 AND risk_score <= 1)", name="risk_score_range"
        ),
        CheckConstraint(
            "(ai_status = 'ok' AND risk_score IS NOT NULL AND ai_result IS NOT NULL)"
            " OR (ai_status <> 'ok' AND risk_score IS NULL AND ai_result IS NULL)",
            name="ai_result_matches_status",
        ),
        CheckConstraint("latency_ms >= 0", name="latency_non_negative"),
    )

    id: Mapped[uuid.UUID] = _uuid_pk()
    intent_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("payment_intents.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
    )
    decision: Mapped[str] = mapped_column(Text, nullable=False)
    risk_score: Mapped[float | None] = mapped_column(REAL, nullable=True)
    rule_violations: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, nullable=False)
    ai_status: Mapped[str] = mapped_column(Text, nullable=False)
    ai_result: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    reasons: Mapped[list[str]] = mapped_column(JSONB, nullable=False)
    user_message: Mapped[str] = mapped_column(Text, nullable=False)
    protection_level: Mapped[str] = mapped_column(Text, nullable=False)
    model: Mapped[str | None] = mapped_column(Text, nullable=True)
    latency_ms: Mapped[int] = mapped_column(Integer, nullable=False)
    created_at: Mapped[datetime] = _created_at()


class Approval(Base):
    __tablename__ = "approvals"

    id: Mapped[uuid.UUID] = _uuid_pk()
    intent_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("payment_intents.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
    )
    approved: Mapped[bool] = mapped_column(Boolean, nullable=False)
    created_at: Mapped[datetime] = _created_at()


class PaymentToken(Base):
    __tablename__ = "payment_tokens"

    jti: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    intent_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("payment_intents.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class Transaction(Base):
    __tablename__ = "transactions"
    __table_args__ = (
        enum_check("mode", TransactionMode),
        CheckConstraint("amount > 0", name="amount_positive"),
        CheckConstraint("balance_after >= 0", name="balance_after_non_negative"),
        # D034: unguarded runs create no intent; guarded transactions always have one.
        CheckConstraint(
            "(mode = 'guarded' AND intent_id IS NOT NULL)"
            " OR (mode = 'unguarded_simulation' AND intent_id IS NULL)",
            name="intent_matches_mode",
        ),
        Index("ix_transactions_wallet_created", "wallet_id", "created_at"),
        Index(
            "uq_transactions_one_per_intent",
            "intent_id",
            unique=True,
            postgresql_where=text("intent_id IS NOT NULL"),
        ),
    )

    id: Mapped[uuid.UUID] = _uuid_pk()
    wallet_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("wallets.id", ondelete="CASCADE"), nullable=False
    )
    intent_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("payment_intents.id", ondelete="CASCADE"), nullable=True
    )
    amount: Mapped[int] = mapped_column(BigInteger, nullable=False)
    payee_account: Mapped[str] = mapped_column(Text, nullable=False)
    payee_name: Mapped[str] = mapped_column(Text, nullable=False)
    mode: Mapped[str] = mapped_column(Text, nullable=False)
    balance_after: Mapped[int] = mapped_column(BigInteger, nullable=False)
    created_at: Mapped[datetime] = _created_at()


class LLMCall(Base):
    __tablename__ = "llm_calls"
    __table_args__ = (
        enum_check("purpose", LLMPurpose),
        CheckConstraint("input_tokens >= 0", name="input_tokens_non_negative"),
        CheckConstraint("output_tokens >= 0", name="output_tokens_non_negative"),
        CheckConstraint("cost_micro_usd >= 0", name="cost_non_negative"),
        Index("ix_llm_calls_created", "created_at"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    session_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("sessions.id", ondelete="SET NULL"), nullable=True
    )
    run_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("agent_runs.id", ondelete="SET NULL"), nullable=True
    )
    purpose: Mapped[str] = mapped_column(Text, nullable=False)
    model: Mapped[str] = mapped_column(Text, nullable=False)
    input_tokens: Mapped[int] = mapped_column(Integer, nullable=False)
    output_tokens: Mapped[int] = mapped_column(Integer, nullable=False)
    cost_micro_usd: Mapped[int] = mapped_column(BigInteger, nullable=False)
    latency_ms: Mapped[int] = mapped_column(Integer, nullable=False)
    ok: Mapped[bool] = mapped_column(Boolean, nullable=False)
    created_at: Mapped[datetime] = _created_at()


class DailyRunCounter(Base):
    """Agent runs started per day (Asia/Ho_Chi_Minh) for GLOBAL_DAILY_RUN_CAP (SPEC §6, D108).

    Kept apart from `agent_runs` because a session reset deletes runs but must not give the
    global quota back.
    """

    __tablename__ = "daily_run_counters"
    __table_args__ = (CheckConstraint("runs >= 0", name="runs_non_negative"),)

    day: Mapped[date] = mapped_column(Date, primary_key=True)
    runs: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
