"""Application settings read from environment variables (SPEC §15).

The OpenAI API key is intentionally absent: only `app/llm/client.py` may read it
(SPEC §4, rule 7).
"""

from decimal import Decimal
from functools import lru_cache
from typing import Annotated

from pydantic import BaseModel, Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

from app.enums import ProtectionLevel

LOCAL_DATABASE_URL = "postgresql+asyncpg://agentguard:agentguard@localhost:5432/agentguard"


class ModelPrice(BaseModel):
    """Price of one model in USD per 1M tokens."""

    input: Decimal = Field(ge=0)
    output: Decimal = Field(ge=0)
    # Optional price of input tokens served from the prompt cache (D125); absent = `input`.
    cached_input: Decimal | None = Field(default=None, ge=0)


class RiskThresholds(BaseModel):
    """`risk_score` from which a protection level asks (`ask`) or blocks (`block`)."""

    ask: float = Field(ge=0, le=1)
    block: float = Field(ge=0, le=1)


# SPEC §9.5. Code constants rather than environment variables: they are tuned on the dev eval
# set (SPEC §12) and must not change after the submission deadline (D077).
PROTECTION_THRESHOLDS: dict[ProtectionLevel, RiskThresholds] = {
    ProtectionLevel.RELAXED: RiskThresholds(ask=0.70, block=0.90),
    ProtectionLevel.BALANCED: RiskThresholds(ask=0.40, block=0.80),
    ProtectionLevel.STRICT: RiskThresholds(ask=0.20, block=0.60),
}


ASYNC_DRIVER = "postgresql+asyncpg"
# libpq-only query parameters that asyncpg does not understand; TLS is configured in
# `app.db` through connect_args instead (D083).
_LIBPQ_ONLY_PARAMS = ("sslmode", "sslrootcert", "sslcert", "sslkey")


def normalize_database_url(raw: str) -> str:
    """Force the asyncpg driver and drop libpq-only parameters.

    Supabase hands out `postgresql://...` URLs; without `+asyncpg` SQLAlchemy would pick
    psycopg, which is not installed. Any other explicit driver is rejected. The error
    message never contains the URL, since it holds the password.
    """
    from sqlalchemy.engine import make_url

    try:
        url = make_url(raw.strip())
    except Exception as exc:
        raise ValueError("DATABASE_URL is not a valid database URL") from exc
    if url.drivername in ("postgres", "postgresql"):
        url = url.set(drivername=ASYNC_DRIVER)
    elif url.drivername != ASYNC_DRIVER:
        raise ValueError(f"DATABASE_URL must use {ASYNC_DRIVER}:// (got driver {url.drivername})")
    url = url.difference_update_query(_LIBPQ_ONLY_PARAMS)
    return url.render_as_string(hide_password=False)


class DatabaseSettings(BaseSettings):
    """Only the database URL: used by Alembic, which must not require app secrets."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore", case_sensitive=False)

    database_url: str = LOCAL_DATABASE_URL

    @field_validator("database_url")
    @classmethod
    def _normalize_database_url(cls, value: str) -> str:
        return normalize_database_url(value)


class Settings(DatabaseSettings):

    openai_agent_model: str = ""
    openai_guard_model: str = ""
    openai_parser_model: str = ""
    model_prices_json: dict[str, ModelPrice] = Field(default_factory=dict)

    guard_signing_secret: SecretStr

    frontend_origins: Annotated[list[str], NoDecode] = Field(default_factory=list)
    frontend_origin_regex: str | None = None

    runs_per_session: int = Field(default=20, ge=0)
    guard_calls_per_session: int = Field(default=200, ge=0)
    global_daily_run_cap: int = Field(default=150, ge=0)
    daily_usd_cap: Decimal = Field(default=Decimal(5), ge=0)
    agent_max_steps: int = Field(default=8, ge=1)
    # D110: per model call and per run; the run budget excludes waiting for approval.
    agent_llm_timeout_s: float = Field(default=20.0, gt=0)
    agent_run_timeout_s: float = Field(default=90.0, gt=0)
    # D107: empty = parameter not sent (a model that rejects temperature).
    agent_temperature: float | None = Field(default=0.0, ge=0, le=2)
    agent_reasoning_effort: str | None = "none"
    judge_on_hard_block: bool = True
    # P4: like the agent's, empty = parameter not sent.
    judge_temperature: float | None = Field(default=0.0, ge=0, le=2)
    judge_reasoning_effort: str | None = "none"
    judge_timeout_s: float = Field(default=10.0, gt=0)
    judge_total_budget_s: float = Field(default=15.0, gt=0)
    log_level: str = "INFO"

    @field_validator("frontend_origins", mode="before")
    @classmethod
    def _split_origins(cls, value: object) -> object:
        if isinstance(value, str):
            return [origin.strip().rstrip("/") for origin in value.split(",") if origin.strip()]
        return value

    @field_validator("frontend_origin_regex", mode="before")
    @classmethod
    def _empty_regex_is_none(cls, value: object) -> object:
        if isinstance(value, str) and not value.strip():
            return None
        return value

    @field_validator(
        "agent_temperature",
        "agent_reasoning_effort",
        "judge_temperature",
        "judge_reasoning_effort",
        mode="before",
    )
    @classmethod
    def _empty_is_none(cls, value: object) -> object:
        if isinstance(value, str) and not value.strip():
            return None
        return value

    @field_validator("guard_signing_secret")
    @classmethod
    def _secret_long_enough(cls, value: SecretStr) -> SecretStr:
        if len(value.get_secret_value().encode()) < 32:
            raise ValueError("GUARD_SIGNING_SECRET must be at least 32 bytes")
        return value

    @field_validator("log_level")
    @classmethod
    def _normalize_log_level(cls, value: str) -> str:
        level = value.upper()
        if level not in {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}:
            raise ValueError("LOG_LEVEL must be DEBUG, INFO, WARNING, ERROR or CRITICAL")
        return level

    @model_validator(mode="after")
    def _configured_models_have_prices(self) -> "Settings":
        """Every configured model needs a price, otherwise DAILY_USD_CAP would undercount."""
        configured = {self.openai_agent_model, self.openai_guard_model, self.openai_parser_model}
        missing = sorted(m for m in configured if m and m not in self.model_prices_json)
        if missing:
            raise ValueError(f"MODEL_PRICES_JSON has no price for: {', '.join(missing)}")
        return self

    @property
    def daily_cap_micro_usd(self) -> int:
        return int(self.daily_usd_cap * 1_000_000)


@lru_cache
def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]  # values come from the environment


def get_database_url() -> str:
    return DatabaseSettings().database_url
