"""Session schemas (SPEC §8.1)."""

from datetime import datetime
from uuid import UUID

from pydantic import Field

from app.enums import ProtectionLevel
from app.schemas.common import ApiModel, Mandate, Money


class SessionCreated(ApiModel):
    session_key: str = Field(
        description="Returned exactly once. Send it as `Authorization: Bearer`."
    )
    wallet_balance: Money
    protection_level: ProtectionLevel
    mandate: Mandate = Field(description="The active mandate of kind `user`.")


class SessionInfo(ApiModel):
    session_id: UUID
    wallet_balance: Money = Field(description="Balance of the main wallet.")
    weekly_spent: Money = Field(description="Amount counted by rule R2 for the main wallet.")
    protection_level: ProtectionLevel
    runs_used: int = Field(ge=0)
    runs_remaining: int = Field(ge=0)
    guard_calls_remaining: int = Field(ge=0)
    active_mandate: Mandate = Field(description="The active mandate of kind `user`.")
    created_at: datetime


class SessionUpdate(ApiModel):
    protection_level: ProtectionLevel
