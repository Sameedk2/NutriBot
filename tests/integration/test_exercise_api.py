"""Exercise log: estimated vs user-entered calories, totals and isolation."""

from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from tests.auth_helpers import bearer, register

pytestmark = pytest.mark.integration

EXERCISE = "/api/v1/exercise"
WEIGHT = "/api/v1/weight"
PROFILE = "/api/v1/profile"
PROFILE_BODY: dict[str, Any] = {
    "date_of_birth": "1990-05-15",
    "sex": "male",
    "height_cm": 175,
    "weight_kg": 80,
    "activity_level": "moderate",
    "goal": "maintenance",
}


async def signed_in(
    api: httpx.AsyncClient, email: str = "a@example.com", profile: bool = True
) -> dict[str, str]:
    headers = bearer((await register(api, email))["tokens"]["access_token"])
    if profile:
        assert (await api.put(PROFILE, json=PROFILE_BODY, headers=headers)).status_code == 201
    return headers


async def add(api: httpx.AsyncClient, headers: dict[str, str], **body: Any) -> dict[str, Any]:
    response = await api.post(EXERCISE, json=body, headers=headers)
    assert response.status_code == 201, response.text
    result: dict[str, Any] = response.json()
    return result


async def test_requires_authentication(api: httpx.AsyncClient) -> None:
    for method, path in [("POST", EXERCISE), ("GET", EXERCISE), ("GET", f"{EXERCISE}/activities")]:
        assert (await api.request(method, path, json={})).status_code == 401


async def test_activity_catalogue(api: httpx.AsyncClient) -> None:
    headers = await signed_in(api)
    activities = (await api.get(f"{EXERCISE}/activities", headers=headers)).json()
    keys = {a["key"] for a in activities}
    assert {"running_10kmh", "yoga", "walking_brisk"} <= keys
    assert all(a["met"] > 0 and a["label"] for a in activities)


async def test_calories_are_estimated_from_met_and_profile_weight(api: httpx.AsyncClient) -> None:
    headers = await signed_in(api)
    entry = await add(api, headers, activity="running_10kmh", duration_min=60)
    assert entry["calories_burned"] == 784.0  # 9.8 MET x 80 kg x 1 h
    assert entry["calories_source"] == "estimated"
    assert entry["name"] == "Running, ~10 km/h"  # defaulted from the activity
    assert "user_id" not in entry


async def test_a_logged_weight_beats_the_profile_weight(api: httpx.AsyncClient) -> None:
    headers = await signed_in(api)
    await api.post(WEIGHT, json={"weight_kg": 70}, headers=headers)
    entry = await add(api, headers, activity="running_10kmh", duration_min=60)
    assert entry["calories_burned"] == 686.0  # 9.8 x 70


async def test_user_entered_calories_are_kept_and_labelled(api: httpx.AsyncClient) -> None:
    headers = await signed_in(api)
    entry = await add(
        api,
        headers,
        name="Morning run",
        activity="running_10kmh",
        duration_min=60,
        calories_burned=612.5,
    )
    assert entry["calories_burned"] == 612.5
    assert entry["calories_source"] == "user_entered"
    assert entry["name"] == "Morning run"


async def test_no_calories_when_neither_given(api: httpx.AsyncClient) -> None:
    headers = await signed_in(api, profile=False)
    entry = await add(api, headers, name="Stretching", duration_min=15)
    assert entry["calories_burned"] is None and entry["calories_source"] is None


async def test_strength_fields(api: httpx.AsyncClient) -> None:
    headers = await signed_in(api)
    entry = await add(
        api, headers, name="Bench press", duration_min=20, sets=4, reps=8, weight_kg=60
    )
    assert (entry["sets"], entry["reps"], entry["weight_kg"]) == (4, 8, 60)


async def test_estimate_needs_a_body_weight(api: httpx.AsyncClient) -> None:
    headers = await signed_in(api, profile=False)
    response = await api.post(
        EXERCISE, json={"activity": "yoga", "duration_min": 30}, headers=headers
    )
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "BODY_WEIGHT_REQUIRED"
    # Entering the calories yourself, or logging a weight, makes it work.
    assert (
        await api.post(
            EXERCISE,
            json={"activity": "yoga", "duration_min": 30, "calories_burned": 90},
            headers=headers,
        )
    ).status_code == 201
    await api.post(WEIGHT, json={"weight_kg": 60}, headers=headers)
    assert (await add(api, headers, activity="yoga", duration_min=30))["calories_burned"] == 75.0


@pytest.mark.parametrize(
    ("body", "code"),
    [
        ({"activity": "teleporting", "duration_min": 30}, "UNKNOWN_ACTIVITY"),
        ({"name": "x", "duration_min": 10, "calories_burned": 1000}, "CALORIES_IMPLAUSIBLE"),
        (
            {"activity": "jump_rope", "duration_min": 1440},
            "CALORIES_IMPLAUSIBLE",
        ),  # estimate > 20000
    ],
)
async def test_business_rules(api: httpx.AsyncClient, body: dict[str, Any], code: str) -> None:
    headers = await signed_in(api)
    response = await api.post(EXERCISE, json=body, headers=headers)
    assert response.status_code == 422
    assert response.json()["error"]["code"] == code


@pytest.mark.parametrize(
    "body",
    [
        {"duration_min": 30},  # neither name nor activity
        {"name": "x", "duration_min": 0},
        {"name": "x", "duration_min": 1441},
        {"name": "  ", "duration_min": 10},
        {"name": "x", "duration_min": 10, "sets": 0},
        {"name": "x", "duration_min": 10, "calories_burned": -1},
        {"name": "x", "duration_min": 10, "calories_source": "estimated"},  # not client-settable
        {"name": "x", "duration_min": 10, "user_id": "x"},
        {"name": "x", "duration_min": 10, "performed_at": "2026-10-01T08:00:00"},
    ],
)
async def test_shape_validation(api: httpx.AsyncClient, body: dict[str, Any]) -> None:
    headers = await signed_in(api)
    response = await api.post(EXERCISE, json=body, headers=headers)
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"


async def test_update_recalculates_estimates_but_keeps_entered_figures(
    api: httpx.AsyncClient,
) -> None:
    headers = await signed_in(api)
    estimated = await add(api, headers, activity="running_10kmh", duration_min=60)
    entered = await add(
        api, headers, activity="running_10kmh", duration_min=60, calories_burned=500
    )

    # Longer session: the estimate follows, the user's own number does not.
    e = await api.patch(f"{EXERCISE}/{estimated['id']}", json={"duration_min": 30}, headers=headers)
    assert (e.json()["calories_burned"], e.json()["calories_source"]) == (392.0, "estimated")
    u = await api.patch(f"{EXERCISE}/{entered['id']}", json={"duration_min": 30}, headers=headers)
    assert (u.json()["calories_burned"], u.json()["calories_source"]) == (500.0, "user_entered")

    # Entering a figure on an estimate flips its source.
    flipped = await api.patch(
        f"{EXERCISE}/{estimated['id']}", json={"calories_burned": 350}, headers=headers
    )
    assert (flipped.json()["calories_burned"], flipped.json()["calories_source"]) == (
        350.0,
        "user_entered",
    )
    # Clearing it falls back to an estimate because the activity is known.
    back = await api.patch(
        f"{EXERCISE}/{estimated['id']}", json={"calories_burned": None}, headers=headers
    )
    assert (back.json()["calories_burned"], back.json()["calories_source"]) == (392.0, "estimated")
    # Removing the activity from an estimated entry leaves the calories unknown.
    unknown = await api.patch(
        f"{EXERCISE}/{estimated['id']}", json={"activity": None}, headers=headers
    )
    assert (unknown.json()["calories_burned"], unknown.json()["calories_source"]) == (None, None)


async def test_update_validation_and_failed_update_changes_nothing(api: httpx.AsyncClient) -> None:
    headers = await signed_in(api)
    entry = await add(api, headers, activity="yoga", duration_min=30)
    url = f"{EXERCISE}/{entry['id']}"
    for body in ({"name": None}, {"duration_min": None}, {"duration_min": 0}, {"user_id": "x"}):
        assert (await api.patch(url, json=body, headers=headers)).status_code == 422
    bad = await api.patch(
        url, json={"activity": "teleporting", "duration_min": 99}, headers=headers
    )
    assert bad.status_code == 422
    after = (await api.get(url, headers=headers)).json()
    assert after["duration_min"] == 30 and after["activity"] == "yoga"
    implausible = await api.patch(url, json={"calories_burned": 5000}, headers=headers)
    assert implausible.json()["error"]["code"] == "CALORIES_IMPLAUSIBLE"
    # Shortening a session below what an entered figure allows is caught too.
    kept = await add(api, headers, name="Run", duration_min=60, calories_burned=900)
    shortened = await api.patch(
        f"{EXERCISE}/{kept['id']}", json={"duration_min": 5}, headers=headers
    )
    assert shortened.json()["error"]["code"] == "CALORIES_IMPLAUSIBLE"


async def test_delete(api: httpx.AsyncClient) -> None:
    headers = await signed_in(api)
    entry = await add(api, headers, activity="yoga", duration_min=30)
    url = f"{EXERCISE}/{entry['id']}"
    assert (await api.delete(url, headers=headers)).status_code == 204
    assert (await api.get(url, headers=headers)).status_code == 404
    assert (await api.delete(url, headers=headers)).status_code == 404


async def test_list_totals_keep_estimated_and_entered_apart(api: httpx.AsyncClient) -> None:
    headers = await signed_in(api)
    await add(api, headers, activity="running_10kmh", duration_min=60)  # 784 estimated
    await add(api, headers, name="Swim", duration_min=45, calories_burned=400)  # entered
    await add(api, headers, name="Stretch", duration_min=15)  # unknown
    listing = (await api.get(EXERCISE, headers=headers)).json()
    assert listing["total"] == 3
    assert listing["totals"] == {
        "entries": 3,
        "duration_min": 120,
        "calories_burned": 1184.0,
        "calories_estimated": 784.0,
        "calories_user_entered": 400.0,
        "entries_without_calories": 1,
    }
    page = (await api.get(EXERCISE, params={"limit": 1}, headers=headers)).json()
    assert (
        len(page["items"]) == 1 and page["totals"]["entries"] == 3
    )  # totals cover the whole range


async def test_range_filters_and_validation(api: httpx.AsyncClient) -> None:
    headers = await signed_in(api)
    old = (datetime.now(UTC) - timedelta(days=10)).isoformat()
    await add(api, headers, name="Old", duration_min=20, performed_at=old)
    await add(api, headers, name="New", duration_min=20)
    assert [e["name"] for e in (await api.get(EXERCISE, headers=headers)).json()["items"]] == [
        "New"
    ]
    wide = (
        await api.get(
            EXERCISE,
            params={
                "start_date": (datetime.now(UTC) - timedelta(days=12)).date().isoformat(),
                "end_date": (datetime.now(UTC) + timedelta(days=1)).date().isoformat(),
            },
            headers=headers,
        )
    ).json()
    assert wide["total"] == 2
    for params in (
        {"start_date": "2026-01-01", "end_date": "2026-12-31"},
        {"start_date": "2026-10-05", "end_date": "2026-10-01"},
        {"limit": 101},
    ):
        assert (await api.get(EXERCISE, params=params, headers=headers)).status_code == 422


async def test_users_cannot_see_or_change_each_others_exercise(
    api: httpx.AsyncClient, engine: AsyncEngine
) -> None:
    alice = await signed_in(api, "alice@example.com")
    bob = await signed_in(api, "bob@example.com")
    entry = await add(api, alice, activity="running_10kmh", duration_min=60)
    url = f"{EXERCISE}/{entry['id']}"

    for response in (
        await api.get(url, headers=bob),
        await api.patch(url, json={"duration_min": 5}, headers=bob),
        await api.delete(url, headers=bob),
    ):
        assert response.status_code == 404
        assert response.json()["error"]["code"] == "EXERCISE_NOT_FOUND"
    bobs = (await api.get(EXERCISE, headers=bob)).json()
    assert bobs["total"] == 0 and bobs["totals"]["calories_burned"] == 0

    mine = (await api.get(url, headers=alice)).json()
    assert mine["duration_min"] == 60 and mine["calories_burned"] == 784.0
    # Bob's weight is used for Bob's estimates, never Alice's.
    await api.post(WEIGHT, json={"weight_kg": 100}, headers=bob)
    assert (await add(api, bob, activity="running_10kmh", duration_min=60))[
        "calories_burned"
    ] == 980.0
    assert (await api.get(url, headers=alice)).json()["calories_burned"] == 784.0

    async with engine.begin() as connection:
        await connection.execute(text("DELETE FROM users"))
        left = (
            await connection.execute(text("SELECT count(*) FROM exercise_entries"))
        ).scalar_one()
    assert left == 0


async def test_update_time_and_strength_fields(api: httpx.AsyncClient) -> None:
    headers = await signed_in(api)
    await api.put(PROFILE, json={**PROFILE_BODY, "timezone": "Asia/Kolkata"}, headers=headers)
    entry = await add(api, headers, name="Squats", duration_min=20)
    base = (datetime.now(UTC) - timedelta(days=4)).replace(
        hour=20, minute=0, second=0, microsecond=0
    )

    moved = await api.patch(
        f"{EXERCISE}/{entry['id']}",
        json={
            "performed_at": base.isoformat(),
            "sets": 5,
            "reps": 5,
            "weight_kg": 100,
            "name": "Heavy squats",
        },
        headers=headers,
    )
    assert moved.status_code == 200, moved.text
    body = moved.json()
    assert body["local_date"] == (base + timedelta(days=1)).date().isoformat()  # 01:30 IST next day
    assert (body["sets"], body["reps"], body["weight_kg"], body["name"]) == (
        5,
        5,
        100,
        "Heavy squats",
    )
    cleared = await api.patch(
        f"{EXERCISE}/{entry['id']}", json={"sets": None, "weight_kg": None}, headers=headers
    )
    assert cleared.json()["sets"] is None and cleared.json()["weight_kg"] is None

    future = (datetime.now(UTC) + timedelta(days=3)).isoformat()
    refused = await api.patch(
        f"{EXERCISE}/{entry['id']}", json={"performed_at": future}, headers=headers
    )
    assert refused.json()["error"]["code"] == "TIME_IN_FUTURE"
