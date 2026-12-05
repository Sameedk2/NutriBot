"""Meals, water and the daily summary against real PostgreSQL."""

from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from tests.auth_helpers import bearer, register

pytestmark = pytest.mark.integration

MEALS = "/api/v1/meals"
WATER = "/api/v1/water"
SUMMARY = "/api/v1/summary/daily"
FOODS = "/api/v1/foods"
PROFILE = "/api/v1/profile"

ROTI: dict[str, Any] = {
    "name": "Test Roti",
    "serving_size": 1,
    "serving_unit": "piece",
    "grams_per_serving": 40,
    "calories": 297,
    "protein_g": 9.5,
    "carbohydrates_g": 56,
    "fat_g": 3.7,
    "fiber_g": 4.0,
}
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


async def signed_in(api: httpx.AsyncClient, email: str = "a@example.com") -> dict[str, str]:
    return bearer((await register(api, email))["tokens"]["access_token"])


async def make_food(api: httpx.AsyncClient, headers: dict[str, str], body: dict[str, Any]) -> str:
    response = await api.post(FOODS, json=body, headers=headers)
    assert response.status_code == 201, response.text
    return str(response.json()["id"])


def hours_ago(hours: float) -> str:
    return (datetime.now(UTC) - timedelta(hours=hours)).isoformat()


async def log_meal(
    api: httpx.AsyncClient, headers: dict[str, str], items: list[dict[str, Any]], **extra: Any
) -> dict[str, Any]:
    body: dict[str, Any] = {"meal_type": "lunch", "items": items, **extra}
    response = await api.post(MEALS, json=body, headers=headers)
    assert response.status_code == 201, response.text
    result: dict[str, Any] = response.json()
    return result


# ------------------------------------------------------------------------------ logging


async def test_requires_authentication(api: httpx.AsyncClient) -> None:
    for method, path in [
        ("POST", MEALS),
        ("GET", MEALS),
        ("GET", f"{MEALS}/00000000-0000-0000-0000-000000000000"),
        ("POST", WATER),
        ("GET", WATER),
        ("GET", SUMMARY),
    ]:
        response = await api.request(method, path, json={})
        assert response.status_code == 401, (method, path)


async def test_server_calculates_nutrients_and_totals(api: httpx.AsyncClient) -> None:
    headers = await signed_in(api)
    roti = await make_food(api, headers, ROTI)
    rice = await make_food(api, headers, RICE)

    meal = await log_meal(
        api,
        headers,
        [{"food_id": roti, "servings": 2}, {"food_id": rice, "quantity_g": 150}],
        notes="  lunch  ",
    )
    by_name = {i["food_name"]: i for i in meal["items"]}
    assert by_name["Test Roti"]["quantity_g"] == 80
    assert by_name["Test Roti"]["calories"] == 237.6
    assert by_name["Test Roti"]["fiber_g"] == 3.2
    assert by_name["Test Rice"]["calories"] == 195.0
    assert by_name["Test Rice"]["protein_g"] == 4.05
    assert meal["totals"]["calories"] == 432.6
    assert meal["totals"]["carbohydrates_g"] == pytest.approx(44.8 + 42.0)
    assert meal["notes"] == "lunch"
    assert "user_id" not in meal


async def test_clients_cannot_supply_nutrients_or_ownership(api: httpx.AsyncClient) -> None:
    headers = await signed_in(api)
    roti = await make_food(api, headers, ROTI)
    for extra_item in ({"calories": 1}, {"protein_g": 99}, {"user_id": "x"}):
        body = {"meal_type": "lunch", "items": [{"food_id": roti, "servings": 1, **extra_item}]}
        assert (await api.post(MEALS, json=body, headers=headers)).status_code == 422
    extras: list[dict[str, Any]] = [{"totals": {}}, {"user_id": "x"}, {"local_date": "2020-01-01"}]
    for extra in extras:
        body = {"meal_type": "lunch", "items": [{"food_id": roti, "servings": 1}], **extra}
        assert (await api.post(MEALS, json=body, headers=headers)).status_code == 422


@pytest.mark.parametrize(
    "item",
    [
        {"servings": 1, "quantity_g": 50},  # both
        {},  # neither
        {"servings": 0},
        {"quantity_g": -5},
        {"quantity_g": 20001},
    ],
)
async def test_item_quantity_validation(api: httpx.AsyncClient, item: dict[str, Any]) -> None:
    headers = await signed_in(api)
    roti = await make_food(api, headers, ROTI)
    body = {"meal_type": "lunch", "items": [{"food_id": roti, **item}]}
    response = await api.post(MEALS, json=body, headers=headers)
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"


async def test_meal_shape_validation(api: httpx.AsyncClient) -> None:
    headers = await signed_in(api)
    roti = await make_food(api, headers, ROTI)
    ok_item = {"food_id": roti, "servings": 1}
    bad_bodies = [
        {"meal_type": "brunch", "items": [ok_item]},
        {"meal_type": "lunch", "items": []},
        {"meal_type": "lunch", "items": [ok_item] * 31},
        {"meal_type": "lunch", "items": [ok_item], "eaten_at": "2026-10-01T12:00:00"},  # naive
        {"meal_type": "lunch", "items": [ok_item], "notes": "x" * 501},
        {"meal_type": "lunch", "items": [{"food_id": "nope", "servings": 1}]},
    ]
    for body in bad_bodies:
        assert (await api.post(MEALS, json=body, headers=headers)).status_code == 422, body


async def test_unknown_archived_and_foreign_foods_are_not_available(api: httpx.AsyncClient) -> None:
    alice = await signed_in(api, "alice@example.com")
    bob = await signed_in(api, "bob@example.com")
    alices = await make_food(api, alice, ROTI)
    archived = await make_food(api, bob, {**RICE, "name": "Old Rice"})
    await api.delete(f"{FOODS}/{archived}", headers=bob)

    for food_id in (alices, archived, "00000000-0000-0000-0000-000000000000"):
        response = await api.post(
            MEALS,
            json={"meal_type": "lunch", "items": [{"food_id": food_id, "servings": 1}]},
            headers=bob,
        )
        assert response.status_code == 422, response.text
        assert response.json()["error"]["code"] == "FOOD_NOT_AVAILABLE"
    assert (await api.get(MEALS, headers=bob)).json()["total"] == 0  # nothing half-saved


async def test_time_bounds(api: httpx.AsyncClient) -> None:
    headers = await signed_in(api)
    roti = await make_food(api, headers, ROTI)
    items = [{"food_id": roti, "servings": 1}]
    future = (datetime.now(UTC) + timedelta(days=3)).isoformat()
    ancient = (datetime.now(UTC) - timedelta(days=900)).isoformat()
    r1 = await api.post(
        MEALS, json={"meal_type": "lunch", "items": items, "eaten_at": future}, headers=headers
    )
    r2 = await api.post(
        MEALS, json={"meal_type": "lunch", "items": items, "eaten_at": ancient}, headers=headers
    )
    assert r1.json()["error"]["code"] == "TIME_IN_FUTURE"
    assert r2.json()["error"]["code"] == "TIME_TOO_OLD"


async def test_snapshot_survives_later_edits_and_archiving_of_the_food(
    api: httpx.AsyncClient,
) -> None:
    headers = await signed_in(api)
    roti = await make_food(api, headers, ROTI)
    meal = await log_meal(api, headers, [{"food_id": roti, "servings": 2}])

    await api.patch(
        f"{FOODS}/{roti}",
        json={"calories": 100, "protein_g": 1, "carbohydrates_g": 20, "fat_g": 1},
        headers=headers,
    )
    await api.delete(f"{FOODS}/{roti}", headers=headers)

    again = (await api.get(f"{MEALS}/{meal['id']}", headers=headers)).json()
    assert again["totals"]["calories"] == 237.6
    assert again["items"][0]["food_name"] == "Test Roti"


# ------------------------------------------------------------ read / update / delete


async def test_get_update_delete_meal(api: httpx.AsyncClient) -> None:
    headers = await signed_in(api)
    roti = await make_food(api, headers, ROTI)
    rice = await make_food(api, headers, RICE)
    meal = await log_meal(api, headers, [{"food_id": roti, "servings": 1}])
    url = f"{MEALS}/{meal['id']}"

    assert (await api.get(url, headers=headers)).json()["id"] == meal["id"]

    renamed = await api.patch(url, json={"meal_type": "dinner", "notes": "late"}, headers=headers)
    assert renamed.status_code == 200
    assert renamed.json()["meal_type"] == "dinner"
    assert renamed.json()["totals"]["calories"] == meal["totals"]["calories"]

    cleared = await api.patch(url, json={"notes": None}, headers=headers)
    assert cleared.json()["notes"] is None

    replaced = await api.patch(
        url, json={"items": [{"food_id": rice, "quantity_g": 100}]}, headers=headers
    )
    assert [i["food_name"] for i in replaced.json()["items"]] == ["Test Rice"]
    assert replaced.json()["totals"]["calories"] == 130.0

    assert (await api.patch(url, json={"meal_type": None}, headers=headers)).status_code == 422
    assert (await api.patch(url, json={"items": []}, headers=headers)).status_code == 422
    assert (
        await api.patch(url, json={"eaten_at": "2026-10-01T10:00:00"}, headers=headers)
    ).status_code == 422

    assert (await api.delete(url, headers=headers)).status_code == 204
    assert (await api.get(url, headers=headers)).status_code == 404
    assert (await api.delete(url, headers=headers)).status_code == 404


async def test_failed_update_changes_nothing(api: httpx.AsyncClient) -> None:
    headers = await signed_in(api)
    roti = await make_food(api, headers, ROTI)
    meal = await log_meal(api, headers, [{"food_id": roti, "servings": 1}])
    bad = await api.patch(
        f"{MEALS}/{meal['id']}",
        json={
            "meal_type": "snack",
            "items": [{"food_id": "00000000-0000-0000-0000-000000000000", "servings": 1}],
        },
        headers=headers,
    )
    assert bad.status_code == 422
    after = (await api.get(f"{MEALS}/{meal['id']}", headers=headers)).json()
    assert after["meal_type"] == "lunch" and after["totals"] == meal["totals"]


async def test_list_meals_by_day_range_and_pagination(api: httpx.AsyncClient) -> None:
    headers = await signed_in(api)
    roti = await make_food(api, headers, ROTI)
    items = [{"food_id": roti, "servings": 1}]
    for hours in (1, 25, 49):
        await log_meal(api, headers, items, eaten_at=hours_ago(hours))

    today = (await api.get(MEALS, headers=headers)).json()
    assert today["total"] >= 1
    everything = (
        await api.get(
            MEALS,
            params={
                "start_date": (datetime.now(UTC) - timedelta(days=5)).date().isoformat(),
                "end_date": (datetime.now(UTC) + timedelta(days=1)).date().isoformat(),
                "limit": 2,
            },
            headers=headers,
        )
    ).json()
    assert everything["total"] == 3 and len(everything["items"]) == 2
    times = [m["eaten_at"] for m in everything["items"]]
    assert times == sorted(times, reverse=True)

    for params in (
        {"start_date": "2026-10-05", "end_date": "2026-10-01"},
        {"start_date": "2026-01-01", "end_date": "2026-12-31"},
        {"limit": 0},
        {"start_date": "garbage"},
    ):
        assert (await api.get(MEALS, params=params, headers=headers)).status_code == 422


# ------------------------------------------------------------------------------ timezones


async def test_days_follow_the_profile_timezone(api: httpx.AsyncClient) -> None:
    headers = await signed_in(api)
    await api.put(PROFILE, json={**PROFILE_BODY, "timezone": "Asia/Kolkata"}, headers=headers)
    roti = await make_food(api, headers, ROTI)
    # 20:00 UTC three days ago is 01:30 the *next* day in India.
    base = (datetime.now(UTC) - timedelta(days=3)).replace(
        hour=20, minute=0, second=0, microsecond=0
    )
    utc_day = base.date().isoformat()
    ist_day = (base + timedelta(days=1)).date().isoformat()

    meal = await log_meal(
        api, headers, [{"food_id": roti, "servings": 1}], eaten_at=base.isoformat()
    )
    assert meal["local_date"] == ist_day

    in_ist = (await api.get(SUMMARY, params={"date": ist_day}, headers=headers)).json()
    in_utc = (await api.get(SUMMARY, params={"date": utc_day}, headers=headers)).json()
    assert in_ist["meal_count"] == 1 and in_ist["timezone"] == "Asia/Kolkata"
    assert in_utc["meal_count"] == 0


async def test_without_a_profile_days_are_utc(api: httpx.AsyncClient) -> None:
    headers = await signed_in(api)
    roti = await make_food(api, headers, ROTI)
    base = (datetime.now(UTC) - timedelta(days=3)).replace(
        hour=23, minute=30, second=0, microsecond=0
    )
    meal = await log_meal(
        api, headers, [{"food_id": roti, "servings": 1}], eaten_at=base.isoformat()
    )
    assert meal["local_date"] == base.date().isoformat()


# ------------------------------------------------------------------------------ water


async def test_water_log_total_and_delete(api: httpx.AsyncClient) -> None:
    headers = await signed_in(api)
    await api.put(PROFILE, json=PROFILE_BODY, headers=headers)
    first = await api.post(WATER, json={"amount_ml": 250}, headers=headers)
    assert first.status_code == 201
    await api.post(WATER, json={"amount_ml": 500}, headers=headers)

    day = (await api.get(WATER, headers=headers)).json()
    assert day["total_ml"] == 750 and len(day["entries"]) == 2
    assert day["target_ml"] == 2800

    assert (await api.delete(f"{WATER}/{first.json()['id']}", headers=headers)).status_code == 204
    assert (await api.get(WATER, headers=headers)).json()["total_ml"] == 500
    assert (await api.delete(f"{WATER}/{first.json()['id']}", headers=headers)).status_code == 404


@pytest.mark.parametrize(
    "body",
    [
        {"amount_ml": 0},
        {"amount_ml": 10001},
        {"amount_ml": 1.5},
        {"amount_ml": 250, "user_id": "x"},
        {"amount_ml": 250, "consumed_at": "2026-10-01T10:00:00"},
    ],
)
async def test_water_validation(api: httpx.AsyncClient, body: dict[str, Any]) -> None:
    headers = await signed_in(api)
    assert (await api.post(WATER, json=body, headers=headers)).status_code == 422


async def test_water_time_bounds_and_no_target_without_profile(api: httpx.AsyncClient) -> None:
    headers = await signed_in(api)
    future = (datetime.now(UTC) + timedelta(days=3)).isoformat()
    response = await api.post(
        WATER, json={"amount_ml": 250, "consumed_at": future}, headers=headers
    )
    assert response.json()["error"]["code"] == "TIME_IN_FUTURE"
    ancient = (datetime.now(UTC) - timedelta(days=900)).isoformat()
    old = await api.post(WATER, json={"amount_ml": 250, "consumed_at": ancient}, headers=headers)
    assert old.json()["error"]["code"] == "TIME_TOO_OLD"
    assert (await api.get(WATER, headers=headers)).json()["target_ml"] is None


# ------------------------------------------------------------------------------ summary


async def test_daily_summary_totals_targets_and_remaining(api: httpx.AsyncClient) -> None:
    headers = await signed_in(api)
    await api.put(PROFILE, json=PROFILE_BODY, headers=headers)
    target = (await api.get(PROFILE, headers=headers)).json()["targets"]
    roti = await make_food(api, headers, ROTI)
    rice = await make_food(api, headers, RICE)

    await log_meal(api, headers, [{"food_id": roti, "servings": 2}], meal_type="breakfast")
    await log_meal(api, headers, [{"food_id": rice, "quantity_g": 150}], meal_type="lunch")
    await log_meal(api, headers, [{"food_id": roti, "servings": 1}], meal_type="lunch")
    await api.post(WATER, json={"amount_ml": 700}, headers=headers)

    summary = (await api.get(SUMMARY, headers=headers)).json()
    assert summary["meal_count"] == 3
    assert summary["totals"]["calories"] == pytest.approx(237.6 + 195.0 + 118.8)
    assert summary["targets"]["calories"] == target["calories"]
    assert summary["remaining"]["calories"] == pytest.approx(target["calories"] - 551.4)
    assert summary["calorie_percent_of_target"] == pytest.approx(
        551.4 / target["calories"] * 100, abs=0.1
    )
    assert list(summary["by_meal_type"]) == ["breakfast", "lunch"]
    assert summary["by_meal_type"]["lunch"]["meal_count"] == 2
    assert summary["by_meal_type"]["lunch"]["calories"] == pytest.approx(195.0 + 118.8)
    assert summary["water"] == {
        "total_ml": 700,
        "target_ml": 2800,
        "remaining_ml": 2100,
        "percent_of_target": 25.0,
    }


async def test_summary_for_an_empty_day_and_without_a_profile(api: httpx.AsyncClient) -> None:
    headers = await signed_in(api)
    summary = (await api.get(SUMMARY, headers=headers)).json()
    assert summary["meal_count"] == 0
    assert summary["totals"]["calories"] == 0
    assert summary["targets"] is None and summary["remaining"] is None
    assert summary["calorie_percent_of_target"] is None
    assert summary["by_meal_type"] == {}
    assert summary["water"]["target_ml"] is None
    assert (
        await api.get(SUMMARY, params={"date": "not-a-date"}, headers=headers)
    ).status_code == 422


async def test_summary_goes_negative_when_target_is_exceeded(api: httpx.AsyncClient) -> None:
    headers = await signed_in(api)
    manual = {"calories": 1200, "protein_g": 80, "carbohydrates_g": 130, "fat_g": 40}
    await api.put(PROFILE, json={**PROFILE_BODY, "manual_targets": manual}, headers=headers)
    rice = await make_food(api, headers, RICE)
    await log_meal(api, headers, [{"food_id": rice, "quantity_g": 1500}])  # 1950 kcal
    summary = (await api.get(SUMMARY, headers=headers)).json()
    assert summary["remaining"]["calories"] == pytest.approx(1200 - 1950)
    assert summary["calorie_percent_of_target"] > 100


# ------------------------------------------------------------------------------ isolation


async def test_users_cannot_see_or_change_each_others_meals_water_or_summary(
    api: httpx.AsyncClient, engine: AsyncEngine
) -> None:
    alice = await signed_in(api, "alice@example.com")
    bob = await signed_in(api, "bob@example.com")
    roti = await make_food(api, alice, ROTI)
    meal = await log_meal(api, alice, [{"food_id": roti, "servings": 2}])
    water = (await api.post(WATER, json={"amount_ml": 300}, headers=alice)).json()
    url = f"{MEALS}/{meal['id']}"

    for response in (
        await api.get(url, headers=bob),
        await api.patch(url, json={"meal_type": "snack"}, headers=bob),
        await api.delete(url, headers=bob),
    ):
        assert response.status_code == 404
        assert response.json()["error"]["code"] == "MEAL_NOT_FOUND"
    deleted = await api.delete(f"{WATER}/{water['id']}", headers=bob)
    assert deleted.status_code == 404

    assert (await api.get(MEALS, headers=bob)).json()["total"] == 0
    assert (await api.get(WATER, headers=bob)).json()["total_ml"] == 0
    bob_summary = (await api.get(SUMMARY, headers=bob)).json()
    assert bob_summary["meal_count"] == 0 and bob_summary["totals"]["calories"] == 0

    # Alice's data is untouched.
    mine = (await api.get(url, headers=alice)).json()
    assert mine["meal_type"] == "lunch" and mine["totals"]["calories"] == 237.6
    assert (await api.get(WATER, headers=alice)).json()["total_ml"] == 300

    # Bob logging his own meal doesn't leak into Alice's day.
    bobs_food = await make_food(api, bob, RICE)
    await log_meal(api, bob, [{"food_id": bobs_food, "quantity_g": 500}])
    assert (await api.get(SUMMARY, headers=alice)).json()["totals"]["calories"] == 237.6


async def test_deleting_a_user_removes_meals_and_water(
    api: httpx.AsyncClient, engine: AsyncEngine
) -> None:
    headers = await signed_in(api)
    roti = await make_food(api, headers, ROTI)
    await log_meal(api, headers, [{"food_id": roti, "servings": 1}])
    await api.post(WATER, json={"amount_ml": 250}, headers=headers)
    async with engine.begin() as connection:
        await connection.execute(text("DELETE FROM users"))
        counts = [
            (await connection.execute(text(query))).scalar_one()
            for query in (
                "SELECT count(*) FROM meals",
                "SELECT count(*) FROM meal_items",
                "SELECT count(*) FROM water_entries",
            )
        ]
    assert counts == [0, 0, 0]


async def test_changing_eaten_at_moves_the_meal_to_the_right_local_day(
    api: httpx.AsyncClient,
) -> None:
    headers = await signed_in(api)
    await api.put(PROFILE, json={**PROFILE_BODY, "timezone": "Asia/Kolkata"}, headers=headers)
    roti = await make_food(api, headers, ROTI)
    meal = await log_meal(api, headers, [{"food_id": roti, "servings": 1}])
    url = f"{MEALS}/{meal['id']}"

    base = (datetime.now(UTC) - timedelta(days=4)).replace(
        hour=20, minute=0, second=0, microsecond=0
    )
    moved = await api.patch(url, json={"eaten_at": base.isoformat()}, headers=headers)
    assert moved.status_code == 200, moved.text
    assert moved.json()["local_date"] == (base + timedelta(days=1)).date().isoformat()

    future = (datetime.now(UTC) + timedelta(days=3)).isoformat()
    refused = await api.patch(url, json={"eaten_at": future}, headers=headers)
    assert refused.json()["error"]["code"] == "TIME_IN_FUTURE"
    assert (await api.get(url, headers=headers)).json()["local_date"] == moved.json()["local_date"]
