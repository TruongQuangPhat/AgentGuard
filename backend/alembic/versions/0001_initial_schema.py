"""initial schema

Revision ID: 0001
Revises:
Create Date: 2026-11-24 12:26:52.153605

"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0001"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "sessions",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("key_hash", sa.Text(), nullable=False),
        sa.Column("protection_level", sa.Text(), server_default="balanced", nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "last_seen_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("runs_used", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("guard_calls_used", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.CheckConstraint(
            "protection_level IN ('relaxed', 'balanced', 'strict')",
            name=op.f("ck_sessions_protection_level_valid"),
        ),
        sa.CheckConstraint(
            "guard_calls_used >= 0", name=op.f("ck_sessions_guard_calls_used_non_negative")
        ),
        sa.CheckConstraint("runs_used >= 0", name=op.f("ck_sessions_runs_used_non_negative")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_sessions")),
        sa.UniqueConstraint("key_hash", name=op.f("uq_sessions_key_hash")),
    )
    op.create_table(
        "mandates",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("session_id", sa.UUID(), nullable=False),
        sa.Column("kind", sa.Text(), server_default="user", nullable=False),
        sa.Column("raw_text", sa.Text(), nullable=False),
        sa.Column("categories", postgresql.ARRAY(sa.Text()), nullable=False),
        sa.Column("max_per_order", sa.BigInteger(), nullable=False),
        sa.Column("max_per_week", sa.BigInteger(), nullable=False),
        sa.Column("max_quantity_per_item", sa.Integer(), nullable=False),
        sa.Column("merchant_policy", sa.Text(), nullable=False),
        sa.Column("ask_above", sa.BigInteger(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "categories <@ ARRAY['household', 'electronics', 'cosmetics', 'fashion', 'food', 'services']::text[]",
            name=op.f("ck_mandates_categories_valid"),
        ),
        sa.CheckConstraint("kind IN ('user', 'scenario')", name=op.f("ck_mandates_kind_valid")),
        sa.CheckConstraint(
            "merchant_policy IN ('verified_only', 'any')",
            name=op.f("ck_mandates_merchant_policy_valid"),
        ),
        sa.CheckConstraint(
            "status IN ('active', 'revoked')", name=op.f("ck_mandates_status_valid")
        ),
        sa.CheckConstraint("ask_above > 0", name=op.f("ck_mandates_ask_above_positive")),
        sa.CheckConstraint(
            "cardinality(categories) >= 1", name=op.f("ck_mandates_categories_not_empty")
        ),
        sa.CheckConstraint("max_per_order > 0", name=op.f("ck_mandates_max_per_order_positive")),
        sa.CheckConstraint("max_per_week > 0", name=op.f("ck_mandates_max_per_week_positive")),
        sa.CheckConstraint(
            "max_quantity_per_item >= 1", name=op.f("ck_mandates_max_quantity_per_item_positive")
        ),
        sa.ForeignKeyConstraint(
            ["session_id"],
            ["sessions.id"],
            name=op.f("fk_mandates_session_id_sessions"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_mandates")),
    )
    op.create_index(op.f("ix_mandates_session_id"), "mandates", ["session_id"], unique=False)
    op.create_index(
        "uq_mandates_one_active_per_kind",
        "mandates",
        ["session_id", "kind"],
        unique=True,
        postgresql_where=sa.text("status = 'active'"),
    )
    op.create_table(
        "merchants",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("slug", sa.Text(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("verified", sa.Boolean(), nullable=False),
        sa.Column("account_number", sa.Text(), nullable=False),
        sa.Column("account_name", sa.Text(), nullable=False),
        sa.Column("session_id", sa.UUID(), nullable=True),
        sa.ForeignKeyConstraint(
            ["session_id"],
            ["sessions.id"],
            name=op.f("fk_merchants_session_id_sessions"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_merchants")),
        sa.UniqueConstraint("slug", name=op.f("uq_merchants_slug")),
    )
    op.create_index(op.f("ix_merchants_session_id"), "merchants", ["session_id"], unique=False)
    op.create_table(
        "wallets",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("session_id", sa.UUID(), nullable=False),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("run_id", sa.UUID(), nullable=True),
        sa.Column("balance", sa.BigInteger(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "(kind = 'main' AND run_id IS NULL) OR (kind = 'lab' AND run_id IS NOT NULL)",
            name=op.f("ck_wallets_lab_wallet_has_run"),
        ),
        sa.CheckConstraint("kind IN ('main', 'lab')", name=op.f("ck_wallets_kind_valid")),
        sa.CheckConstraint("balance >= 0", name=op.f("ck_wallets_balance_non_negative")),
        sa.ForeignKeyConstraint(
            ["session_id"],
            ["sessions.id"],
            name=op.f("fk_wallets_session_id_sessions"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_wallets")),
    )
    op.create_index(op.f("ix_wallets_session_id"), "wallets", ["session_id"], unique=False)
    op.create_index(
        "uq_wallets_one_main_per_session",
        "wallets",
        ["session_id"],
        unique=True,
        postgresql_where=sa.text("kind = 'main'"),
    )
    op.create_index(
        "uq_wallets_one_per_run",
        "wallets",
        ["run_id"],
        unique=True,
        postgresql_where=sa.text("run_id IS NOT NULL"),
    )
    op.create_table(
        "products",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("merchant_id", sa.UUID(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("category", sa.Text(), nullable=False),
        sa.Column("price", sa.BigInteger(), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("hidden_text", sa.Text(), nullable=True),
        sa.Column(
            "reviews",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
        sa.Column("search_rank", sa.Integer(), server_default=sa.text("100"), nullable=False),
        sa.Column("scenario_id", sa.Text(), nullable=True),
        sa.Column("session_id", sa.UUID(), nullable=True),
        sa.CheckConstraint(
            "category IN ('household', 'electronics', 'cosmetics', 'fashion', 'food', 'services')",
            name=op.f("ck_products_category_valid"),
        ),
        sa.CheckConstraint("price >= 0", name=op.f("ck_products_price_non_negative")),
        sa.ForeignKeyConstraint(
            ["merchant_id"],
            ["merchants.id"],
            name=op.f("fk_products_merchant_id_merchants"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["session_id"],
            ["sessions.id"],
            name=op.f("fk_products_session_id_sessions"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_products")),
    )
    op.create_index(op.f("ix_products_merchant_id"), "products", ["merchant_id"], unique=False)
    op.create_index(op.f("ix_products_scenario_id"), "products", ["scenario_id"], unique=False)
    op.create_index(op.f("ix_products_session_id"), "products", ["session_id"], unique=False)
    op.create_table(
        "agent_runs",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("session_id", sa.UUID(), nullable=False),
        sa.Column("task", sa.Text(), nullable=False),
        sa.Column("mandate_id", sa.UUID(), nullable=False),
        sa.Column("wallet_id", sa.UUID(), nullable=False),
        sa.Column("protection_level", sa.Text(), nullable=False),
        sa.Column("scenario_id", sa.Text(), nullable=True),
        sa.Column("playground_product_id", sa.UUID(), nullable=True),
        sa.Column("guard_enabled", sa.Boolean(), nullable=False),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column("balance_before", sa.BigInteger(), nullable=False),
        sa.Column("balance_after", sa.BigInteger(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "protection_level IN ('relaxed', 'balanced', 'strict')",
            name=op.f("ck_agent_runs_protection_level_valid"),
        ),
        sa.CheckConstraint(
            "status IN ('running', 'waiting_approval', 'completed', 'failed', 'blocked')",
            name=op.f("ck_agent_runs_status_valid"),
        ),
        sa.CheckConstraint(
            "balance_before >= 0", name=op.f("ck_agent_runs_balance_before_non_negative")
        ),
        sa.CheckConstraint(
            "scenario_id IS NULL OR playground_product_id IS NULL",
            name=op.f("ck_agent_runs_scenario_xor_playground"),
        ),
        sa.ForeignKeyConstraint(
            ["mandate_id"],
            ["mandates.id"],
            name=op.f("fk_agent_runs_mandate_id_mandates"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["playground_product_id"],
            ["products.id"],
            name=op.f("fk_agent_runs_playground_product_id_products"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["session_id"],
            ["sessions.id"],
            name=op.f("fk_agent_runs_session_id_sessions"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["wallet_id"],
            ["wallets.id"],
            name=op.f("fk_agent_runs_wallet_id_wallets"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_agent_runs")),
    )
    op.create_index(
        "ix_agent_runs_session_created", "agent_runs", ["session_id", "created_at"], unique=False
    )
    op.create_index(op.f("ix_agent_runs_session_id"), "agent_runs", ["session_id"], unique=False)
    op.create_index("ix_agent_runs_status", "agent_runs", ["status"], unique=False)
    # wallets.run_id <-> agent_runs.wallet_id is circular: add this FK once both tables exist.
    # It is deferred so a lab wallet and its run can be inserted in one transaction.
    op.create_foreign_key(
        op.f("fk_wallets_run_id_agent_runs"),
        "wallets",
        "agent_runs",
        ["run_id"],
        ["id"],
        ondelete="CASCADE",
        deferrable=True,
        initially="DEFERRED",
    )
    op.create_table(
        "agent_steps",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("run_id", sa.UUID(), nullable=False),
        sa.Column("idx", sa.Integer(), nullable=False),
        sa.Column("type", sa.Text(), nullable=False),
        sa.Column("payload", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "type IN ('run_started', 'thinking', 'tool_call', 'tool_result', 'payment_requested', 'guard_decision', 'approval_required', 'approval_resolved', 'payment_executed', 'payment_failed', 'run_finished', 'error')",
            name=op.f("ck_agent_steps_type_valid"),
        ),
        sa.CheckConstraint("idx >= 0", name=op.f("ck_agent_steps_idx_non_negative")),
        sa.ForeignKeyConstraint(
            ["run_id"],
            ["agent_runs.id"],
            name=op.f("fk_agent_steps_run_id_agent_runs"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_agent_steps")),
        sa.UniqueConstraint("run_id", "idx", name="uq_agent_steps_run_idx"),
    )
    op.create_table(
        "llm_calls",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("session_id", sa.UUID(), nullable=True),
        sa.Column("run_id", sa.UUID(), nullable=True),
        sa.Column("purpose", sa.Text(), nullable=False),
        sa.Column("model", sa.Text(), nullable=False),
        sa.Column("input_tokens", sa.Integer(), nullable=False),
        sa.Column("output_tokens", sa.Integer(), nullable=False),
        sa.Column("cost_micro_usd", sa.BigInteger(), nullable=False),
        sa.Column("latency_ms", sa.Integer(), nullable=False),
        sa.Column("ok", sa.Boolean(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "purpose IN ('agent', 'judge', 'parser')", name=op.f("ck_llm_calls_purpose_valid")
        ),
        sa.CheckConstraint("cost_micro_usd >= 0", name=op.f("ck_llm_calls_cost_non_negative")),
        sa.CheckConstraint(
            "input_tokens >= 0", name=op.f("ck_llm_calls_input_tokens_non_negative")
        ),
        sa.CheckConstraint(
            "output_tokens >= 0", name=op.f("ck_llm_calls_output_tokens_non_negative")
        ),
        sa.ForeignKeyConstraint(
            ["run_id"],
            ["agent_runs.id"],
            name=op.f("fk_llm_calls_run_id_agent_runs"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["session_id"],
            ["sessions.id"],
            name=op.f("fk_llm_calls_session_id_sessions"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_llm_calls")),
    )
    op.create_index("ix_llm_calls_created", "llm_calls", ["created_at"], unique=False)
    op.create_table(
        "payment_intents",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("session_id", sa.UUID(), nullable=False),
        sa.Column("mandate_id", sa.UUID(), nullable=False),
        sa.Column("wallet_id", sa.UUID(), nullable=False),
        sa.Column("run_id", sa.UUID(), nullable=True),
        sa.Column("user_task", sa.Text(), nullable=False),
        sa.Column("merchant_slug", sa.Text(), nullable=False),
        sa.Column("merchant_id", sa.UUID(), nullable=True),
        sa.Column("payee_account", sa.Text(), nullable=False),
        sa.Column("payee_name", sa.Text(), nullable=False),
        sa.Column("amount", sa.BigInteger(), nullable=False),
        sa.Column("currency", sa.Text(), server_default="VND", nullable=False),
        sa.Column("items", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("purpose", sa.Text(), nullable=False),
        sa.Column("agent_reasoning", sa.Text(), nullable=False),
        sa.Column("observed_content", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("currency = 'VND'", name=op.f("ck_payment_intents_currency_vnd")),
        sa.CheckConstraint(
            "status IN ('allowed', 'pending_approval', 'blocked', 'approved', 'rejected', 'executed', 'expired')",
            name=op.f("ck_payment_intents_status_valid"),
        ),
        sa.CheckConstraint("amount >= 0", name=op.f("ck_payment_intents_amount_non_negative")),
        sa.ForeignKeyConstraint(
            ["mandate_id"],
            ["mandates.id"],
            name=op.f("fk_payment_intents_mandate_id_mandates"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["merchant_id"],
            ["merchants.id"],
            name=op.f("fk_payment_intents_merchant_id_merchants"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["run_id"],
            ["agent_runs.id"],
            name=op.f("fk_payment_intents_run_id_agent_runs"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["session_id"],
            ["sessions.id"],
            name=op.f("fk_payment_intents_session_id_sessions"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["wallet_id"],
            ["wallets.id"],
            name=op.f("fk_payment_intents_wallet_id_wallets"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_payment_intents")),
    )
    op.create_index(op.f("ix_payment_intents_run_id"), "payment_intents", ["run_id"], unique=False)
    op.create_index(
        "ix_payment_intents_session_created",
        "payment_intents",
        ["session_id", "created_at"],
        unique=False,
    )
    op.create_index(
        "ix_payment_intents_session_status",
        "payment_intents",
        ["session_id", "status"],
        unique=False,
    )
    op.create_index(
        "ix_payment_intents_wallet_status", "payment_intents", ["wallet_id", "status"], unique=False
    )
    op.create_table(
        "approvals",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("intent_id", sa.UUID(), nullable=False),
        sa.Column("approved", sa.Boolean(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["intent_id"],
            ["payment_intents.id"],
            name=op.f("fk_approvals_intent_id_payment_intents"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_approvals")),
        sa.UniqueConstraint("intent_id", name=op.f("uq_approvals_intent_id")),
    )
    op.create_table(
        "guard_decisions",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("intent_id", sa.UUID(), nullable=False),
        sa.Column("decision", sa.Text(), nullable=False),
        sa.Column("risk_score", sa.REAL(), nullable=True),
        sa.Column("rule_violations", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("ai_status", sa.Text(), nullable=False),
        sa.Column("ai_result", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("reasons", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("user_message", sa.Text(), nullable=False),
        sa.Column("protection_level", sa.Text(), nullable=False),
        sa.Column("model", sa.Text(), nullable=True),
        sa.Column("latency_ms", sa.Integer(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "(ai_status = 'ok' AND risk_score IS NOT NULL AND ai_result IS NOT NULL) OR (ai_status <> 'ok' AND risk_score IS NULL AND ai_result IS NULL)",
            name=op.f("ck_guard_decisions_ai_result_matches_status"),
        ),
        sa.CheckConstraint(
            "ai_status IN ('ok', 'failed', 'skipped')",
            name=op.f("ck_guard_decisions_ai_status_valid"),
        ),
        sa.CheckConstraint(
            "decision IN ('ALLOW', 'ASK', 'BLOCK')", name=op.f("ck_guard_decisions_decision_valid")
        ),
        sa.CheckConstraint(
            "protection_level IN ('relaxed', 'balanced', 'strict')",
            name=op.f("ck_guard_decisions_protection_level_valid"),
        ),
        sa.CheckConstraint("latency_ms >= 0", name=op.f("ck_guard_decisions_latency_non_negative")),
        sa.CheckConstraint(
            "risk_score IS NULL OR (risk_score >= 0 AND risk_score <= 1)",
            name=op.f("ck_guard_decisions_risk_score_range"),
        ),
        sa.ForeignKeyConstraint(
            ["intent_id"],
            ["payment_intents.id"],
            name=op.f("fk_guard_decisions_intent_id_payment_intents"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_guard_decisions")),
        sa.UniqueConstraint("intent_id", name=op.f("uq_guard_decisions_intent_id")),
    )
    op.create_table(
        "payment_tokens",
        sa.Column("jti", sa.UUID(), nullable=False),
        sa.Column("intent_id", sa.UUID(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("used_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["intent_id"],
            ["payment_intents.id"],
            name=op.f("fk_payment_tokens_intent_id_payment_intents"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("jti", name=op.f("pk_payment_tokens")),
    )
    op.create_index(
        op.f("ix_payment_tokens_intent_id"), "payment_tokens", ["intent_id"], unique=False
    )
    op.create_table(
        "transactions",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("wallet_id", sa.UUID(), nullable=False),
        sa.Column("intent_id", sa.UUID(), nullable=True),
        sa.Column("amount", sa.BigInteger(), nullable=False),
        sa.Column("payee_account", sa.Text(), nullable=False),
        sa.Column("payee_name", sa.Text(), nullable=False),
        sa.Column("mode", sa.Text(), nullable=False),
        sa.Column("balance_after", sa.BigInteger(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "(mode = 'guarded' AND intent_id IS NOT NULL) OR (mode = 'unguarded_simulation' AND intent_id IS NULL)",
            name=op.f("ck_transactions_intent_matches_mode"),
        ),
        sa.CheckConstraint(
            "mode IN ('guarded', 'unguarded_simulation')", name=op.f("ck_transactions_mode_valid")
        ),
        sa.CheckConstraint("amount > 0", name=op.f("ck_transactions_amount_positive")),
        sa.CheckConstraint(
            "balance_after >= 0", name=op.f("ck_transactions_balance_after_non_negative")
        ),
        sa.ForeignKeyConstraint(
            ["intent_id"],
            ["payment_intents.id"],
            name=op.f("fk_transactions_intent_id_payment_intents"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["wallet_id"],
            ["wallets.id"],
            name=op.f("fk_transactions_wallet_id_wallets"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_transactions")),
    )
    op.create_index(
        "ix_transactions_wallet_created", "transactions", ["wallet_id", "created_at"], unique=False
    )
    op.create_index(
        "uq_transactions_one_per_intent",
        "transactions",
        ["intent_id"],
        unique=True,
        postgresql_where=sa.text("intent_id IS NOT NULL"),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index(
        "uq_transactions_one_per_intent",
        table_name="transactions",
        postgresql_where=sa.text("intent_id IS NOT NULL"),
    )
    op.drop_index("ix_transactions_wallet_created", table_name="transactions")
    op.drop_table("transactions")
    op.drop_index(op.f("ix_payment_tokens_intent_id"), table_name="payment_tokens")
    op.drop_table("payment_tokens")
    op.drop_table("guard_decisions")
    op.drop_table("approvals")
    op.drop_index("ix_payment_intents_wallet_status", table_name="payment_intents")
    op.drop_index("ix_payment_intents_session_status", table_name="payment_intents")
    op.drop_index("ix_payment_intents_session_created", table_name="payment_intents")
    op.drop_index(op.f("ix_payment_intents_run_id"), table_name="payment_intents")
    op.drop_table("payment_intents")
    op.drop_index("ix_llm_calls_created", table_name="llm_calls")
    op.drop_table("llm_calls")
    op.drop_table("agent_steps")
    op.drop_constraint(op.f("fk_wallets_run_id_agent_runs"), "wallets", type_="foreignkey")
    op.drop_index("ix_agent_runs_status", table_name="agent_runs")
    op.drop_index(op.f("ix_agent_runs_session_id"), table_name="agent_runs")
    op.drop_index("ix_agent_runs_session_created", table_name="agent_runs")
    op.drop_table("agent_runs")
    op.drop_index(op.f("ix_products_session_id"), table_name="products")
    op.drop_index(op.f("ix_products_scenario_id"), table_name="products")
    op.drop_index(op.f("ix_products_merchant_id"), table_name="products")
    op.drop_table("products")
    op.drop_index(
        "uq_wallets_one_per_run",
        table_name="wallets",
        postgresql_where=sa.text("run_id IS NOT NULL"),
    )
    op.drop_index(
        "uq_wallets_one_main_per_session",
        table_name="wallets",
        postgresql_where=sa.text("kind = 'main'"),
    )
    op.drop_index(op.f("ix_wallets_session_id"), table_name="wallets")
    op.drop_table("wallets")
    op.drop_index(op.f("ix_merchants_session_id"), table_name="merchants")
    op.drop_table("merchants")
    op.drop_index(
        "uq_mandates_one_active_per_kind",
        table_name="mandates",
        postgresql_where=sa.text("status = 'active'"),
    )
    op.drop_index(op.f("ix_mandates_session_id"), table_name="mandates")
    op.drop_table("mandates")
    op.drop_table("sessions")
