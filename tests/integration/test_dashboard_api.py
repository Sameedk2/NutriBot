"""Dashboard: one call that combines every feature, scoped to the caller."""

from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
import pytest

from tests.auth_helpers import bearer, register

pytestmark = pytest.mark.integration

DASH = "/api/v1/dashboard"
FOODS = "/api/v1/foods"
MEALS = "/api/v1/meals"
WATER = "/api/v1/water"
WEIGHT = "/api/v1/weight"
EXERCISE = "/api/v1/exercise"
PROFILE = "/api/v1/profile"

RICE: dict[str, Any] = {
    "name": "Test Rice",
    "serving_size": 1,
    "serving_unit": "cup",
    "grams_per_serving": 150,
    "calories": 130,
    "protein_g": 2.7,
    "carbohydrates_g": 28,
    "fat_g": 0.3,
    "fiber_g": 0.4,
}
PROFILE_BODY: dict[str, Any] = {
    "date_of_birth": "1990-05-15",
    "sex": "male",
    "height_cm": 175,
    "weight_kg": 80,
    "activity_level": "moderate",
    "goal": "maintenance",
}


def ago(days: int) -> str:
    return (datetime.now(UTC) - timedelta(days=days)).isoformat()


def local_day(days: int) -> str:
    return (datetime.now(UTC) - timedelta(days=days)).date().isoformat()


async def signed_in(
    api: httpx.AsyncClient, email: str = "a@example.com", profile: bool = True
) -> dict[str, str]:
    headers = bearer((await register(api, email))["tokens"]["access_token"])
    if profile:
        assert (await api.put(PROFILE, json=PROFILE_BODY, headers=headers)).status_code == 201
    return headers


async def rice(api: httpx.AsyncClient, headers: dict[str, str]) -> str:
    response = await api.post(FOODS, json=RICE, headers=headers)
    return str(response.json()["id"])


async def eat(
    api: httpx.AsyncClient, headers: dict[str, str], food: str, kcal: float, days_back: int = 0
) -> None:
    grams = kcal / 1.3  # 130 kcal per 100 g
    body: dict[str, Any] = {"meal_type": "lunch", "items": [{"food_id": food, "quantity_g": grams}]}
    if days_back:
        body["eaten_at"] = ago(days_back)
    assert (await api.post(MEALS, json=body, headers=headers)).status_code == 201


async def test_requires_authentication(api: httpx.AsyncClient) -> None:
    assert (await api.get(DASH)).status_code == 401


async def test_dashboard_for_a_brand_new_user(api: httpx.AsyncClient) -> None:
    headers = await signed_in(api, profile=False)
    dash = (await api.get(DASH, headers=headers)).json()
    assert dash["profile"] == {
        "has_profile": False,
        "goal": None,
        "target_source": None,
        "targets": None,
    }
    assert dash["today"]["meal_count"] == 0 and dash["today"]["totals"]["calories"] == 0
    assert dash["exercise_today"]["entries"] == 0 and dash["net_calories"] == 0
    assert dash["weight"]["points"] == [] and dash["weight"]["latest_weight_kg"] is None
    week = dash["week"]
    assert week["days"] == 7 and len(week["daily"]) == 7
    assert week["days_logged"] == 0 and week["logging_streak_days"] == 0
    assert week["days_on_target"] is None
    assert week["averages"] == {
        "calories": None,
        "protein_g": None,
        "water_ml": None,
        "exercise_calories_burned": None,
    }
    assert [d["date"] for d in week["daily"]] == sorted(d["date"] for d in week["daily"])
    assert week["daily"][-1]["date"] == dash["date"]


async def test_dashboard_combines_every_feature(api: httpx.AsyncClient) -> None:
    headers = await signed_in(api)
    target = (await api.get(PROFILE, headers=headers)).json()["targets"]["calories"]
    food = await rice(api, headers)

    await eat(api, headers, food, target)  # today: on target
    await eat(api, headers, food, target, days_back=1)  # yesterday: on target
    await eat(api, headers, food, target / 2, days_back=2)  # two days ago: way under
    await eat(api, headers, food, target, days_back=4)  # after a gap on day 3

    await api.post(WATER, json={"amount_ml": 500}, headers=headers)
    await api.post(WATER, json={"amount_ml": 750, "consumed_at": ago(1)}, headers=headers)
    await api.post(
        EXERCISE, json={"name": "Swim", "duration_min": 45, "calories_burned": 300}, headers=headers
    )
    await api.post(
        EXERCISE,
        json={"name": "Run", "duration_min": 30, "calories_burned": 200, "performed_at": ago(1)},
        headers=headers,
    )
    await api.post(WEIGHT, json={"weight_kg": 79.0, "recorded_at": ago(5)}, headers=headers)
    await api.post(WEIGHT, json={"weight_kg": 78.5}, headers=headers)

    dash = (await api.get(DASH, headers=headers)).json()

    assert dash["profile"]["has_profile"] is True and dash["profile"]["goal"] == "maintenance"
    assert dash["profile"]["targets"]["calories"] == target
    assert dash["today"]["totals"]["calories"] == pytest.approx(target, abs=1)
    assert dash["today"]["water"]["total_ml"] == 500
    assert dash["exercise_today"]["calories_user_entered"] == 300
    assert dash["net_calories"] == pytest.approx(
        dash["today"]["totals"]["calories"] - 300, abs=0.01
    )
    assert dash["weight"]["latest_weight_kg"] == 78.5 and len(dash["weight"]["points"]) == 2

    week = dash["week"]
    by_date = {d["date"]: d for d in week["daily"]}
    assert len(week["daily"]) == 7
    assert by_date[local_day(0)]["meal_count"] == 1
    assert by_date[local_day(1)]["water_ml"] == 750
    assert by_date[local_day(1)]["exercise_calories_burned"] == 200
    assert by_date[local_day(3)]["meal_count"] == 0 and by_date[local_day(3)]["calories"] == 0
    assert week["days_logged"] == 4
    assert week["days_on_target"] == 3  # today, yesterday and day 4
    assert week["logging_streak_days"] == 3  # today, yesterday, day 2; day 3 is the gap
    expected_average = (target + target + target / 2 + target) / 4
    assert week["averages"]["calories"] == pytest.approx(expected_average, abs=1)
    assert week["averages"]["water_ml"] == pytest.approx((500 + 750) / 2)
    assert week["averages"]["exercise_calories_burned"] == pytest.approx(250)


async def test_the_streak_survives_a_day_still_in_progress(api: httpx.AsyncClient) -> None:
    headers = await signed_in(api)
    food = await rice(api, headers)
    await eat(api, headers, food, 500, days_back=1)
    await eat(api, headers, food, 500, days_back=2)
    assert (await api.get(DASH, headers=headers)).json()["week"]["logging_streak_days"] == 2
    await eat(api, headers, food, 500)
    assert (await api.get(DASH, headers=headers)).json()["week"]["logging_streak_days"] == 3


async def test_streak_can_exceed_the_week_window(api: httpx.AsyncClient) -> None:
    headers = await signed_in(api)
    food = await rice(api, headers)
    for back in range(0, 12):
        await eat(api, headers, food, 400, days_back=back)
    week = (await api.get(DASH, params={"week_days": 7}, headers=headers)).json()["week"]
    assert week["days_logged"] == 7 and week["logging_streak_days"] == 12


async def test_date_parameter_moves_the_day_and_the_week(api: httpx.AsyncClient) -> None:
    headers = await signed_in(api)
    food = await rice(api, headers)
    await eat(api, headers, food, 650, days_back=1)
    await eat(api, headers, food, 300, days_back=2)
    dash = (await api.get(DASH, params={"date": local_day(1)}, headers=headers)).json()
    assert dash["date"] == local_day(1)
    assert dash["today"]["totals"]["calories"] == pytest.approx(650, abs=1)
    assert dash["week"]["end_date"] == local_day(1)
    assert dash["week"]["logging_streak_days"] == 2


async def test_window_parameters(api: httpx.AsyncClient) -> None:
    headers = await signed_in(api)
    dash = (
        await api.get(DASH, params={"week_days": 14, "weight_days": 90}, headers=headers)
    ).json()
    assert len(dash["week"]["daily"]) == 14 and dash["weight"]["days"] == 90
    for params in (
        {"week_days": 2},
        {"week_days": 32},
        {"weight_days": 6},
        {"weight_days": 366},
        {"date": "nope"},
    ):
        assert (await api.get(DASH, params=params, headers=headers)).status_code == 422


async def test_no_target_means_no_on_target_count_but_everything_else_works(
    api: httpx.AsyncClient,
) -> None:
    headers = await signed_in(api, profile=False)
    food = await rice(api, headers)
    await eat(api, headers, food, 1000)
    week = (await api.get(DASH, headers=headers)).json()["week"]
    assert week["days_on_target"] is None and week["days_logged"] == 1
    assert week["averages"]["calories"] == pytest.approx(1000, abs=1)


async def test_dashboard_only_ever_contains_the_callers_data(api: httpx.AsyncClient) -> None:
    alice = await signed_in(api, "alice@example.com")
    bob = await signed_in(api, "bob@example.com")
    food = await rice(api, alice)
    await eat(api, alice, food, 800)
    await api.post(WATER, json={"amount_ml": 900}, headers=alice)
    await api.post(WEIGHT, json={"weight_kg": 70}, headers=alice)
    await api.post(
        EXERCISE, json={"name": "Run", "duration_min": 30, "calories_burned": 250}, headers=alice
    )

    dash = (await api.get(DASH, headers=bob)).json()
    assert dash["today"]["meal_count"] == 0 and dash["today"]["water"]["total_ml"] == 0
    assert dash["exercise_today"]["entries"] == 0 and dash["weight"]["points"] == []
    assert dash["week"]["days_logged"] == 0 and dash["week"]["logging_streak_days"] == 0
    assert all(
        d["calories"] == 0 and d["water_ml"] == 0 and d["exercise_calories_burned"] == 0
        for d in dash["week"]["daily"]
    )

    mine = (await api.get(DASH, headers=alice)).json()
    assert mine["today"]["meal_count"] == 1 and mine["today"]["water"]["total_ml"] == 900


async def test_days_follow_the_profile_timezone(api: httpx.AsyncClient) -> None:
    headers = await signed_in(api, profile=False)
    await api.put(PROFILE, json={**PROFILE_BODY, "timezone": "Asia/Kolkata"}, headers=headers)
    food = await rice(api, headers)
    base = (datetime.now(UTC) - timedelta(days=3)).replace(
        hour=20, minute=0, second=0, microsecond=0
    )
    body = {
        "meal_type": "dinner",
        "eaten_at": base.isoformat(),
        "items": [{"food_id": food, "quantity_g": 100}],
    }
    await api.post(MEALS, json=body, headers=headers)
    ist_day = (base + timedelta(days=1)).date().isoformat()
    dash = (await api.get(DASH, headers=headers)).json()
    assert dash["timezone"] == "Asia/Kolkata"
    assert {d["date"]: d["meal_count"] for d in dash["week"]["daily"]}[ist_day] == 1
