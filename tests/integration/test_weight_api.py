"""Weight log and trend against real PostgreSQL."""

from datetime import UTC, date, datetime, timedelta
from typing import Any

import httpx
import pytest

from app.services.weight_trend import DailyWeight, smooth
from tests.auth_helpers import bearer, register

pytestmark = pytest.mark.integration

WEIGHT = "/api/v1/weight"
PROFILE = "/api/v1/profile"
PROFILE_BODY: dict[str, Any] = {
    "date_of_birth": "1990-05-15",
    "sex": "male",
    "height_cm": 175,
    "weight_kg": 80,
    "activity_level": "moderate",
    "goal": "fat_loss",
}


async def signed_in(api: httpx.AsyncClient, email: str = "a@example.com") -> dict[str, str]:
    return bearer((await register(api, email))["tokens"]["access_token"])


def days_ago(days: float) -> str:
    return (datetime.now(UTC) - timedelta(days=days)).isoformat()


async def log(
    api: httpx.AsyncClient, headers: dict[str, str], kg: float, days: float = 0
) -> dict[str, Any]:
    body: dict[str, Any] = {"weight_kg": kg}
    if days:
        body["recorded_at"] = days_ago(days)
    response = await api.post(WEIGHT, json=body, headers=headers)
    assert response.status_code == 201, response.text
    result: dict[str, Any] = response.json()
    return result


async def test_requires_authentication(api: httpx.AsyncClient) -> None:
    for method, path in [("POST", WEIGHT), ("GET", WEIGHT), ("GET", f"{WEIGHT}/trend")]:
        assert (await api.request(method, path, json={})).status_code == 401


async def test_log_get_update_delete(api: httpx.AsyncClient) -> None:
    headers = await signed_in(api)
    entry = await log(api, headers, 72.456)
    assert entry["weight_kg"] == 72.46 and entry["advisories"] == []
    assert "user_id" not in entry

    url = f"{WEIGHT}/{entry['id']}"
    assert (await api.get(url, headers=headers)).json()["weight_kg"] == 72.46
    fixed = await api.patch(url, json={"weight_kg": 71.2}, headers=headers)
    assert fixed.status_code == 200 and fixed.json()["weight_kg"] == 71.2
    assert (await api.delete(url, headers=headers)).status_code == 204
    assert (await api.get(url, headers=headers)).status_code == 404
    assert (await api.delete(url, headers=headers)).status_code == 404


@pytest.mark.parametrize(
    "body",
    [
        {"weight_kg": 29.9},
        {"weight_kg": 300.1},
        {"weight_kg": "heavy"},
        {},
        {"weight_kg": 70, "user_id": "x"},
        {"weight_kg": 70, "recorded_at": "2026-10-01T08:00:00"},  # no timezone
    ],
)
async def test_validation(api: httpx.AsyncClient, body: dict[str, Any]) -> None:
    headers = await signed_in(api)
    response = await api.post(WEIGHT, json=body, headers=headers)
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"


async def test_time_bounds_and_patch_validation(api: httpx.AsyncClient) -> None:
    headers = await signed_in(api)
    future = (datetime.now(UTC) + timedelta(days=3)).isoformat()
    ancient = (datetime.now(UTC) - timedelta(days=900)).isoformat()
    assert (
        await api.post(WEIGHT, json={"weight_kg": 70, "recorded_at": future}, headers=headers)
    ).json()["error"]["code"] == "TIME_IN_FUTURE"
    assert (
        await api.post(WEIGHT, json={"weight_kg": 70, "recorded_at": ancient}, headers=headers)
    ).json()["error"]["code"] == "TIME_TOO_OLD"
    entry = await log(api, headers, 70)
    url = f"{WEIGHT}/{entry['id']}"
    assert (await api.patch(url, json={"weight_kg": None}, headers=headers)).status_code == 422
    assert (await api.patch(url, json={"recorded_at": future}, headers=headers)).status_code == 422


async def test_large_jump_is_flagged_but_saved(api: httpx.AsyncClient) -> None:
    headers = await signed_in(api)
    await log(api, headers, 72, days=1)
    jump = await log(api, headers, 82)  # +10 kg in a day: probably a typo
    assert jump["advisories"] == ["LARGE_CHANGE"]
    assert (await api.get(WEIGHT, headers=headers)).json()["total"] == 2
    gradual = await log(api, headers, 82.5)
    assert gradual["advisories"] == []


async def test_list_defaults_to_last_30_days_newest_first(api: httpx.AsyncClient) -> None:
    headers = await signed_in(api)
    for kg, days in [(70, 40), (71, 20), (72, 10), (73, 1)]:
        await log(api, headers, kg, days)
    listed = (await api.get(WEIGHT, headers=headers)).json()
    assert listed["total"] == 3
    assert [e["weight_kg"] for e in listed["items"]] == [73, 72, 71]
    page = (await api.get(WEIGHT, params={"limit": 1, "offset": 1}, headers=headers)).json()
    assert [e["weight_kg"] for e in page["items"]] == [72]
    for params in (
        {"limit": 0},
        {"start_date": "x"},
        {"start_date": "2026-10-05", "end_date": "2026-10-01"},
    ):
        assert (await api.get(WEIGHT, params=params, headers=headers)).status_code == 422


# ------------------------------------------------------------------------------ trend


async def test_trend_points_smoothing_and_rate(api: httpx.AsyncClient) -> None:
    headers = await signed_in(api)
    readings = [(10, 80.0), (8, 79.0), (5, 78.5), (3, 78.0), (1, 77.5)]
    for days, kg in readings:
        await log(api, headers, kg, days)
    # A second reading on the same day replaces the earlier one in the trend.
    await log(api, headers, 78.4, 5 - 0.01)

    trend = (await api.get(f"{WEIGHT}/trend", headers=headers)).json()
    assert trend["days"] == 30 and len(trend["points"]) == 5
    today = date.fromisoformat(trend["end_date"])
    expected = smooth(
        [DailyWeight(today - timedelta(days=d), 78.4 if d == 5 else kg) for d, kg in readings][:]
    )
    assert [p["trend_kg"] for p in trend["points"]] == [p.trend_kg for p in expected]
    assert [p["weight_kg"] for p in trend["points"]][2] == 78.4
    assert trend["latest_weight_kg"] == 77.5
    assert trend["latest_trend_kg"] == expected[-1].trend_kg
    assert trend["change_kg"] == pytest.approx(expected[-1].trend_kg - 80.0, abs=0.01)
    assert trend["weekly_rate_kg"] < 0
    assert trend["target_weight_kg"] is None and trend["progress_percent"] is None


async def test_trend_with_target_and_profile_drift(api: httpx.AsyncClient) -> None:
    headers = await signed_in(api)
    await api.put(PROFILE, json={**PROFILE_BODY, "target_weight_kg": 70}, headers=headers)
    await log(api, headers, 80, days=10)
    await log(api, headers, 77, days=1)

    trend = (await api.get(f"{WEIGHT}/trend", headers=headers)).json()
    assert trend["target_weight_kg"] == 70
    assert trend["remaining_to_target_kg"] == pytest.approx(trend["latest_trend_kg"] - 70, abs=0.01)
    assert 0 < trend["progress_percent"] < 50
    assert trend["profile_weight_kg"] == 80
    assert trend["profile_weight_out_of_date"] is True  # 77 vs 80
    # Logging weight never silently changes the profile (which drives calorie targets).
    assert (await api.get(PROFILE, headers=headers)).json()["weight_kg"] == 80


async def test_trend_when_empty_and_param_bounds(api: httpx.AsyncClient) -> None:
    headers = await signed_in(api)
    trend = (await api.get(f"{WEIGHT}/trend", headers=headers)).json()
    assert trend["points"] == [] and trend["latest_weight_kg"] is None
    assert trend["change_kg"] is None and trend["weekly_rate_kg"] is None
    assert trend["profile_weight_out_of_date"] is False
    for days in (6, 366, "x"):
        assert (
            await api.get(f"{WEIGHT}/trend", params={"days": days}, headers=headers)
        ).status_code == 422
    assert (
        await api.get(f"{WEIGHT}/trend", params={"days": 7}, headers=headers)
    ).status_code == 200


async def test_local_day_follows_profile_timezone(api: httpx.AsyncClient) -> None:
    headers = await signed_in(api)
    await api.put(PROFILE, json={**PROFILE_BODY, "timezone": "Asia/Kolkata"}, headers=headers)
    base = (datetime.now(UTC) - timedelta(days=3)).replace(
        hour=20, minute=0, second=0, microsecond=0
    )
    entry = (
        await api.post(
            WEIGHT, json={"weight_kg": 75, "recorded_at": base.isoformat()}, headers=headers
        )
    ).json()
    assert entry["local_date"] == (base + timedelta(days=1)).date().isoformat()


# ------------------------------------------------------------------------------ isolation


async def test_users_cannot_see_or_change_each_others_weights(api: httpx.AsyncClient) -> None:
    alice = await signed_in(api, "alice@example.com")
    bob = await signed_in(api, "bob@example.com")
    entry = await log(api, alice, 70)
    url = f"{WEIGHT}/{entry['id']}"

    for response in (
        await api.get(url, headers=bob),
        await api.patch(url, json={"weight_kg": 99}, headers=bob),
        await api.delete(url, headers=bob),
    ):
        assert response.status_code == 404
        assert response.json()["error"]["code"] == "WEIGHT_ENTRY_NOT_FOUND"
    assert (await api.get(WEIGHT, headers=bob)).json()["total"] == 0
    assert (await api.get(f"{WEIGHT}/trend", headers=bob)).json()["points"] == []

    assert (await api.get(url, headers=alice)).json()["weight_kg"] == 70
    await log(api, bob, 95)
    alice_trend = (await api.get(f"{WEIGHT}/trend", headers=alice)).json()
    assert [p["weight_kg"] for p in alice_trend["points"]] == [70]


async def test_changing_recorded_at_moves_the_reading_to_the_right_day(
    api: httpx.AsyncClient,
) -> None:
    headers = await signed_in(api)
    await api.put(PROFILE, json={**PROFILE_BODY, "timezone": "Asia/Kolkata"}, headers=headers)
    entry = await log(api, headers, 75)
    base = (datetime.now(UTC) - timedelta(days=4)).replace(
        hour=20, minute=0, second=0, microsecond=0
    )
    moved = await api.patch(
        f"{WEIGHT}/{entry['id']}", json={"recorded_at": base.isoformat()}, headers=headers
    )
    assert moved.status_code == 200, moved.text
    assert moved.json()["local_date"] == (base + timedelta(days=1)).date().isoformat()
