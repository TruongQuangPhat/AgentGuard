"""Health check schema."""

from typing import Literal

from app.schemas.common import ApiModel


class HealthStatus(ApiModel):
    status: Literal["ok"]
    db: Literal["ok"]
