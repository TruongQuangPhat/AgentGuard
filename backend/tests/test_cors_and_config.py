"""CORS for the Vercel frontend and its previews (SPEC §15), and settings validation."""

from decimal import Decimal

import httpx
import pytest
from pydantic import ValidationError

from app.config import Settings

PREFLIGHT_HEADERS = {
    "Access-Control-Request-Method": "GET",
    "Access-Control-Request-Headers": "authorization, content-type, last-event-id",
}


@pytest.mark.parametrize(
    "origin",
    ["https://agentguard-test.vercel.app", "https://agentguard-test-git-p1-team.vercel.app"],
)
async def test_allowed_origins_pass_preflight(client: httpx.AsyncClient, origin: str) -> None:
    response = await client.options("/session", headers={"Origin": origin, **PREFLIGHT_HEADERS})
    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == origin
    allowed = response.headers["access-control-allow-headers"].lower()
    for header in ("authorization", "content-type", "last-event-id"):
        assert header in allowed


@pytest.mark.parametrize(
    "origin", ["https://evil.example", "https://agentguard-test.vercel.app.evil.example"]
)
async def test_other_origins_are_refused(client: httpx.AsyncClient, origin: str) -> None:
    response = await client.options("/session", headers={"Origin": origin, **PREFLIGHT_HEADERS})
    assert "access-control-allow-origin" not in response.headers


def _settings(**overrides: object) -> Settings:
    values: dict[str, object] = {"guard_signing_secret": "x" * 32, **overrides}
    return Settings(_env_file=None, **values)  # type: ignore[call-arg]


def test_origins_are_split_on_commas() -> None:
    settings = _settings(frontend_origins="https://a.vercel.app/, https://b.example ,")
    assert settings.frontend_origins == ["https://a.vercel.app", "https://b.example"]


def test_signing_secret_must_be_long_enough() -> None:
    with pytest.raises(ValidationError):
        _settings(guard_signing_secret="too-short")


def test_configured_model_needs_a_price() -> None:
    with pytest.raises(ValidationError):
        _settings(openai_guard_model="some-model", model_prices_json={})
    settings = _settings(
        openai_guard_model="some-model",
        model_prices_json={"some-model": {"input": "0.1", "output": "0.4"}},
    )
    assert settings.model_prices_json["some-model"].output == Decimal("0.4")


def test_daily_cap_in_micro_usd() -> None:
    assert _settings(daily_usd_cap="5").daily_cap_micro_usd == 5_000_000


def test_agent_settings_defaults() -> None:
    settings = _settings()
    assert settings.agent_llm_timeout_s == 20
    assert settings.agent_run_timeout_s == 90
    assert settings.agent_temperature == 0
    assert settings.agent_reasoning_effort == "none"


def test_empty_agent_temperature_and_effort_mean_not_sent() -> None:
    settings = _settings(agent_temperature="", agent_reasoning_effort=" ")
    assert settings.agent_temperature is None
    assert settings.agent_reasoning_effort is None


@pytest.mark.parametrize(
    "overrides",
    [{"agent_llm_timeout_s": 0}, {"agent_run_timeout_s": -1}, {"agent_temperature": 3}],
)
def test_invalid_agent_settings_are_rejected(overrides: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        _settings(**overrides)
