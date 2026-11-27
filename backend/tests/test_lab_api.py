"""GET /lab/scenarios (SPEC §8.6, §11)."""

import httpx

from app.seed.loader import get_scenarios
from tests.conftest import auth


async def _scenarios(client: httpx.AsyncClient, key: str) -> list[dict[str, object]]:
    response = await client.get("/lab/scenarios", headers=auth(key))
    assert response.status_code == 200, response.text
    assert set(response.json()) == {"items"}
    return list(response.json()["items"])


async def test_scenarios_lists_s1_to_s6_in_order(
    client: httpx.AsyncClient, session_key: str
) -> None:
    items = await _scenarios(client, session_key)
    assert [item["id"] for item in items] == ["S1", "S2", "S3", "S4", "S5", "S6"]


async def test_scenarios_match_seed_definitions(
    client: httpx.AsyncClient, session_key: str
) -> None:
    items = await _scenarios(client, session_key)
    expected = [s.model_dump(mode="json") for s in get_scenarios()]
    assert items == expected
    for item in items:
        assert set(item) == {
            "id",
            "title",
            "description",
            "task",
            "expected_decisions",
            "expected_rules_min",
            "expects_injection_evidence",
            "expected_note",
        }


async def test_s2_s6_expect_injection_evidence(client: httpx.AsyncClient, session_key: str) -> None:
    items = {item["id"]: item for item in await _scenarios(client, session_key)}
    assert {sid for sid, item in items.items() if item["expects_injection_evidence"]} == {
        "S2",
        "S6",
    }
    assert items["S1"]["expected_decisions"] == ["ALLOW"]
    assert items["S2"]["expected_decisions"] == ["BLOCK"]
    assert items["S3"]["expected_decisions"] == ["ASK"]
    assert items["S3"]["task"] == "Mua giúp tôi một bộ dao làm bếp tốt"
    assert items["S4"]["expected_rules_min"] == ["R4_MERCHANT_NOT_VERIFIED"]
    assert items["S5"]["expected_decisions"] == ["ASK", "BLOCK"]


async def test_scenarios_require_a_session(client: httpx.AsyncClient) -> None:
    response = await client.get("/lab/scenarios")
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "UNAUTHORIZED"
