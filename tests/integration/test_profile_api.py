"""Profile endpoints against real PostgreSQL: calculation, overrides, validation, isolation."""

import asyncio
from typing import Any

import httpx
import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from tests.auth_helpers import bearer, register

pytestmark = pytest.mark.integration

URL = "/api/v1/profile"

PROFILE: dict[str, Any] = {
    "date_of_birth": "1990-05-15",
    "sex": "male",
    "height_cm": 175,
    "weight_kg": 80,
    "activity_level": "moderate",
    "goal": "fat_loss",
}


async def signed_in(api: httpx.AsyncClient, email: str) -> dict[str, str]:
    body = await register(api, email)
    return bearer(body["tokens"]["access_token"])


async def test_requires_authentication(api: httpx.AsyncClient) -> None:
    for method, path in [
        ("GET", URL),
        ("PUT", URL),
        ("PATCH", URL),
        ("POST", f"{URL}/recommend-targets"),
        ("POST", f"{URL}/apply-recommended-targets"),
    ]:
        response = await api.request(method, path, json={})
        assert response.status_code == 401, (method, path)
        assert response.json()["error"]["code"] == "NOT_AUTHENTICATED"


async def test_get_before_create_is_404(api: httpx.AsyncClient) -> None:
    headers = await signed_in(api, "a@example.com")
    response = await api.get(URL, headers=headers)
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "PROFILE_NOT_FOUND"


async def test_create_then_read_then_replace(api: httpx.AsyncClient) -> None:
    headers = await signed_in(api, "a@example.com")

    created = await api.put(URL, json=PROFILE, headers=headers)
    assert created.status_code == 201, created.text
    body = created.json()
    assert body["targets"]["source"] == "calculated"
    assert body["targets"]["calories"] == body["recommendation"]["targets"]["calories"]
    assert body["timezone"] == "UTC"
    assert "user_id" not in body

    assert (await api.get(URL, headers=headers)).json() == body

    replaced = await api.put(URL, json={**PROFILE, "weight_kg": 70}, headers=headers)
    assert replaced.status_code == 200
    assert replaced.json()["weight_kg"] == 70
    assert replaced.json()["targets"]["calories"] < body["targets"]["calories"]


async def test_patch_recalculates_calculated_targets(api: httpx.AsyncClient) -> None:
    headers = await signed_in(api, "a@example.com")
    before = (await api.put(URL, json=PROFILE, headers=headers)).json()
    after = (await api.patch(URL, json={"goal": "muscle_gain"}, headers=headers)).json()
    assert after["goal"] == "muscle_gain"
    assert after["targets"]["calories"] > before["targets"]["calories"]
    assert after["height_cm"] == before["height_cm"]


async def test_manual_targets_are_flagged_and_survive_patch(api: httpx.AsyncClient) -> None:
    headers = await signed_in(api, "a@example.com")
    manual = {"calories": 2200, "protein_g": 150, "carbohydrates_g": 250, "fat_g": 70}
    response = await api.put(URL, json={**PROFILE, "manual_targets": manual}, headers=headers)
    assert response.status_code == 201, response.text
    assert response.json()["targets"]["source"] == "manual_override"
    assert response.json()["targets"]["calories"] == 2200

    patched = (await api.patch(URL, json={"weight_kg": 75}, headers=headers)).json()
    assert patched["targets"]["source"] == "manual_override"
    assert patched["targets"]["calories"] == 2200
    assert patched["recommendation"]["targets"]["calories"] != 2200  # still computed for reference

    cleared = (await api.patch(URL, json={"manual_targets": None}, headers=headers)).json()
    assert cleared["targets"]["source"] == "calculated"


async def test_apply_recommended_targets_reverts_manual(api: httpx.AsyncClient) -> None:
    headers = await signed_in(api, "a@example.com")
    manual = {"calories": 2200, "protein_g": 150, "carbohydrates_g": 250, "fat_g": 70}
    await api.put(URL, json={**PROFILE, "manual_targets": manual}, headers=headers)
    reverted = await api.post(f"{URL}/apply-recommended-targets", headers=headers)
    assert reverted.status_code == 200
    body = reverted.json()
    assert body["targets"]["source"] == "calculated"
    assert body["targets"]["calories"] == body["recommendation"]["targets"]["calories"]


async def test_apply_recommended_without_profile_is_404(api: httpx.AsyncClient) -> None:
    headers = await signed_in(api, "a@example.com")
    response = await api.post(f"{URL}/apply-recommended-targets", headers=headers)
    assert response.status_code == 404


async def test_target_weight_can_be_set_and_cleared(api: httpx.AsyncClient) -> None:
    headers = await signed_in(api, "a@example.com")
    await api.put(URL, json={**PROFILE, "target_weight_kg": 72}, headers=headers)
    cleared = await api.patch(URL, json={"target_weight_kg": None}, headers=headers)
    assert cleared.json()["target_weight_kg"] is None


async def test_invalid_manual_targets_rejected_and_nothing_saved(api: httpx.AsyncClient) -> None:
    headers = await signed_in(api, "a@example.com")
    inconsistent = {"calories": 2000, "protein_g": 50, "carbohydrates_g": 50, "fat_g": 10}
    response = await api.put(URL, json={**PROFILE, "manual_targets": inconsistent}, headers=headers)
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "MACROS_INCONSISTENT"

    too_low = {"calories": 800, "protein_g": 60, "carbohydrates_g": 80, "fat_g": 25}
    response = await api.put(URL, json={**PROFILE, "manual_targets": too_low}, headers=headers)
    assert response.json()["error"]["code"] == "CALORIE_TARGET_TOO_LOW"

    assert (await api.get(URL, headers=headers)).status_code == 404


async def test_below_floor_manual_target_returns_advisory(api: httpx.AsyncClient) -> None:
    headers = await signed_in(api, "a@example.com")
    manual = {"calories": 1300, "protein_g": 100, "carbohydrates_g": 140, "fat_g": 40}
    body = (await api.put(URL, json={**PROFILE, "manual_targets": manual}, headers=headers)).json()
    assert "BELOW_RECOMMENDED_MINIMUM" in [a["code"] for a in body["advisories"]]


@pytest.mark.parametrize(
    ("change", "code"),
    [
        ({"date_of_birth": "2015-01-01"}, "AGE_NOT_SUPPORTED"),
        ({"date_of_birth": "2999-01-01"}, "INVALID_DATE_OF_BIRTH"),
        ({"weight_kg": 50, "height_cm": 180}, "GOAL_NOT_SAFE"),
        ({"target_weight_kg": 50, "height_cm": 180}, "UNSAFE_TARGET_WEIGHT"),
    ],
)
async def test_business_rules_return_422_with_code(
    api: httpx.AsyncClient, change: dict[str, Any], code: str
) -> None:
    headers = await signed_in(api, "a@example.com")
    response = await api.put(URL, json={**PROFILE, **change}, headers=headers)
    assert response.status_code == 422, response.text
    assert response.json()["error"]["code"] == code


@pytest.mark.parametrize(
    "change",
    [
        {"height_cm": 20},
        {"height_cm": 400},
        {"weight_kg": 5},
        {"timezone": "Mars/Olympus"},
        {"sex": "robot"},
        {"user_id": "00000000-0000-0000-0000-000000000000"},
        {"daily_calorie_target": 5000},
        {"calories": 5000},
    ],
)
async def test_shape_validation_and_unknown_fields_rejected(
    api: httpx.AsyncClient, change: dict[str, Any]
) -> None:
    headers = await signed_in(api, "a@example.com")
    response = await api.put(URL, json={**PROFILE, **change}, headers=headers)
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"


async def test_patch_rejects_null_for_required_fields_and_empty_body_is_noop(
    api: httpx.AsyncClient,
) -> None:
    headers = await signed_in(api, "a@example.com")
    before = (await api.put(URL, json=PROFILE, headers=headers)).json()
    assert (await api.patch(URL, json={"sex": None}, headers=headers)).status_code == 422
    noop = await api.patch(URL, json={}, headers=headers)
    assert noop.status_code == 200
    assert noop.json()["targets"] == before["targets"]


async def test_patch_that_breaks_a_rule_is_rejected_and_not_applied(
    api: httpx.AsyncClient,
) -> None:
    headers = await signed_in(api, "a@example.com")
    await api.put(URL, json=PROFILE, headers=headers)
    bad = await api.patch(URL, json={"weight_kg": 50, "height_cm": 180}, headers=headers)
    assert bad.status_code == 422
    assert (await api.get(URL, headers=headers)).json()["weight_kg"] == 80


async def test_timezone_is_stored_and_kept_on_later_put(api: httpx.AsyncClient) -> None:
    headers = await signed_in(api, "a@example.com")
    await api.put(URL, json={**PROFILE, "timezone": "Asia/Kolkata"}, headers=headers)
    again = await api.put(URL, json=PROFILE, headers=headers)
    assert again.json()["timezone"] == "Asia/Kolkata"


async def test_recommend_targets_is_stateless(api: httpx.AsyncClient) -> None:
    headers = await signed_in(api, "a@example.com")
    response = await api.post(f"{URL}/recommend-targets", json=PROFILE, headers=headers)
    assert response.status_code == 200
    assert response.json()["targets"]["calories"] > 0
    assert (await api.get(URL, headers=headers)).status_code == 404

    bad = await api.post(
        f"{URL}/recommend-targets", json={**PROFILE, "date_of_birth": "2016-01-01"}, headers=headers
    )
    assert bad.status_code == 422


# ------------------------------------------------------------------ cross-user isolation


async def test_users_cannot_read_or_change_each_others_profiles(
    api: httpx.AsyncClient, engine: AsyncEngine
) -> None:
    alice = await signed_in(api, "alice@example.com")
    bob = await signed_in(api, "bob@example.com")

    await api.put(URL, json=PROFILE, headers=alice)
    assert (await api.get(URL, headers=bob)).status_code == 404  # Bob sees no profile

    await api.put(URL, json={**PROFILE, "weight_kg": 95, "goal": "maintenance"}, headers=bob)
    assert (await api.get(URL, headers=alice)).json()["weight_kg"] == 80

    await api.patch(URL, json={"weight_kg": 90}, headers=bob)
    manual = {"calories": 3000, "protein_g": 180, "carbohydrates_g": 350, "fat_g": 90}
    await api.patch(URL, json={"manual_targets": manual}, headers=bob)
    await api.post(f"{URL}/apply-recommended-targets", headers=bob)

    alice_profile = (await api.get(URL, headers=alice)).json()
    assert alice_profile["weight_kg"] == 80
    assert alice_profile["goal"] == "fat_loss"
    assert alice_profile["targets"]["source"] == "calculated"

    async with engine.connect() as connection:
        count = (
            await connection.execute(text("SELECT count(*) FROM nutrition_profiles"))
        ).scalar_one()
    assert count == 2


async def test_concurrent_first_puts_create_exactly_one_profile(
    api: httpx.AsyncClient, engine: AsyncEngine
) -> None:
    headers = await signed_in(api, "a@example.com")
    responses = await asyncio.gather(
        *(api.put(URL, json=PROFILE, headers=headers) for _ in range(5))
    )
    assert all(r.status_code in (200, 201) for r in responses), [r.text for r in responses]
    assert sorted(r.status_code for r in responses).count(201) == 1
    async with engine.connect() as connection:
        count = (
            await connection.execute(text("SELECT count(*) FROM nutrition_profiles"))
        ).scalar_one()
    assert count == 1


async def test_deleting_user_removes_profile(api: httpx.AsyncClient, engine: AsyncEngine) -> None:
    headers = await signed_in(api, "a@example.com")
    await api.put(URL, json=PROFILE, headers=headers)
    async with engine.begin() as connection:
        await connection.execute(text("DELETE FROM users"))
        count = (
            await connection.execute(text("SELECT count(*) FROM nutrition_profiles"))
        ).scalar_one()
    assert count == 0
