"""Simulated wallet schemas (SPEC §8.3)."""

from uuid import UUID

from pydantic import Field

from app.schemas.common import ApiModel, Money, Transaction


class WalletInfo(ApiModel):
    balance: Money
    weekly_spent: Money
    transactions: list[Transaction] = Field(description="The 20 most recent transactions.")


class WalletExecuteRequest(ApiModel):
    intent_id: UUID
    payment_token: str = Field(min_length=1, max_length=2000)


class WalletExecuteResult(ApiModel):
    transaction: Transaction
    balance_before: Money
    balance_after: Money
