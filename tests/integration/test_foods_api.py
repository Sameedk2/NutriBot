"""Food catalogue: seeding, search, custom foods, and cross-user isolation."""

import asyncio
from typing import Any

import httpx
import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, async_sessionmaker

from app.data.indian_foods import INDIAN_FOODS
from app.services.food_seed import seed_foods
from tests.auth_helpers import bearer, register

pytestmark = pytest.mark.integration

URL = "/api/v1/foods"

MY_FOOD: dict[str, Any] = {
    "name": "Mom's Special Dal",
    "serving_size": 1,
    "serving_unit": "katori",
    "grams_per_serving": 150,
    "calories": 110,
    "protein_g": 6,
    "carbohydrates_g": 14,
    "fat_g": 3.5,
}


async def seed(engine: AsyncEngine) -> None:
    async with async_sessionmaker(engine, expire_on_commit=False)() as session:
        await seed_foods(session)


async def signed_in(api: httpx.AsyncClient, email: str) -> dict[str, str]:
    body = await register(api, email)
    return bearer(body["tokens"]["access_token"])


async def names(api: httpx.AsyncClient, headers: dict[str, str], **params: Any) -> list[str]:
    response = await api.get(URL, params=params, headers=headers)
    assert response.status_code == 200, response.text
    return [item["name"] for item in response.json()["items"]]


# ------------------------------------------------------------------------------ seeding


async def test_seed_is_idempotent_and_updates_in_place(engine: AsyncEngine) -> None:
    async with async_sessionmaker(engine, expire_on_commit=False)() as session:
        first = await seed_foods(session)
        second = await seed_foods(session)
    assert first.created == len(INDIAN_FOODS) and first.updated == 0
    assert second.created == 0 and second.updated == len(INDIAN_FOODS)
    async with engine.connect() as connection:
        count = (await connection.execute(text("SELECT count(*) FROM foods"))).scalar_one()
        owners = (
            await connection.execute(text("SELECT count(*) FROM foods WHERE owner_id IS NOT NULL"))
        ).scalar_one()
    assert count == len(INDIAN_FOODS) and owners == 0

    # A corrected row updates the existing food instead of duplicating it.
    corrected = [INDIAN_FOODS[0]._replace(calories=300)]
    async with async_sessionmaker(engine, expire_on_commit=False)() as session:
        result = await seed_foods(session, corrected)
    assert (result.created, result.updated) == (0, 1)
    async with engine.connect() as connection:
        kcal = (
            await connection.execute(
                text("SELECT calories FROM foods WHERE external_id = :id"),
                {"id": f"in-{INDIAN_FOODS[0].slug}"},
            )
        ).scalar_one()
    assert float(kcal) == 300.0


# ------------------------------------------------------------------------------ search


async def test_requires_authentication(api: httpx.AsyncClient) -> None:
    assert (await api.get(URL)).status_code == 401
    assert (await api.post(URL, json=MY_FOOD)).status_code == 401


async def test_search_finds_indian_foods_by_name_and_alias(
    api: httpx.AsyncClient, engine: AsyncEngine
) -> None:
    await seed(engine)
    headers = await signed_in(api, "a@example.com")

    assert "Roti / Chapati (plain)" in await names(api, headers, q="roti")
    assert "Roti / Chapati (plain)" in await names(api, headers, q="chapati")
    assert any("Paneer" in n for n in await names(api, headers, q="paneer"))
    assert any("Rajma" in n for n in await names(api, headers, q="rajma"))
    assert any("Toor" in n for n in await names(api, headers, q="arhar"))
    assert await names(api, headers, q="ROTI") == await names(api, headers, q="roti")
    assert await names(api, headers, q="zzzzqq") == []


async def test_search_ranks_exact_then_prefix_and_tolerates_typos(
    api: httpx.AsyncClient, engine: AsyncEngine
) -> None:
    await seed(engine)
    headers = await signed_in(api, "a@example.com")
    ranked = await names(api, headers, q="idli")
    assert ranked[0] == "Idli"
    typo = await names(api, headers, q="panner")  # one letter off: used only when nothing matches
    assert "Paneer (full-fat)" in typo
    assert "paneer" in typo[0].lower()  # whole-word matches outrank partial ones
    # A literal hit suppresses fuzzy noise.
    assert all("paneer" in n.lower() for n in await names(api, headers, q="paneer"))


async def test_search_multiple_words_must_all_match(
    api: httpx.AsyncClient, engine: AsyncEngine
) -> None:
    await seed(engine)
    headers = await signed_in(api, "a@example.com")
    result = await names(api, headers, q="dal makhani")
    assert "Dal Makhani" in result
    assert all("dal" in n.lower() or "makhani" in n.lower() for n in result)


async def test_like_wildcards_in_query_are_literal(
    api: httpx.AsyncClient, engine: AsyncEngine
) -> None:
    await seed(engine)
    headers = await signed_in(api, "a@example.com")
    assert await names(api, headers, q="%") == []
    assert await names(api, headers, q="_") == []


async def test_pagination_is_stable_and_reports_total(
    api: httpx.AsyncClient, engine: AsyncEngine
) -> None:
    await seed(engine)
    headers = await signed_in(api, "a@example.com")
    first = (await api.get(URL, params={"limit": 10}, headers=headers)).json()
    second = (await api.get(URL, params={"limit": 10, "offset": 10}, headers=headers)).json()
    assert first["total"] == len(INDIAN_FOODS) == second["total"]
    ids = [i["id"] for i in first["items"]] + [i["id"] for i in second["items"]]
    assert len(set(ids)) == 20
    for bad in ({"limit": 0}, {"limit": 101}, {"offset": -1}, {"scope": "everything"}):
        assert (await api.get(URL, params=bad, headers=headers)).status_code == 422


async def test_get_one_food(api: httpx.AsyncClient, engine: AsyncEngine) -> None:
    await seed(engine)
    headers = await signed_in(api, "a@example.com")
    item = (await api.get(URL, params={"q": "idli"}, headers=headers)).json()["items"][0]
    response = await api.get(f"{URL}/{item['id']}", headers=headers)
    assert response.status_code == 200
    assert response.json()["source"] == "seed"
    assert response.json()["is_custom"] is False
    missing = await api.get(f"{URL}/00000000-0000-0000-0000-000000000000", headers=headers)
    assert missing.status_code == 404
    assert missing.json()["error"]["code"] == "FOOD_NOT_FOUND"
    assert (await api.get(f"{URL}/not-a-uuid", headers=headers)).status_code == 422


# ------------------------------------------------------------------------------ custom foods


async def test_create_read_search_update_archive_custom_food(api: httpx.AsyncClient) -> None:
    headers = await signed_in(api, "a@example.com")

    created = await api.post(URL, json=MY_FOOD, headers=headers)
    assert created.status_code == 201, created.text
    food = created.json()
    assert food["source"] == "user" and food["is_custom"] is True
    assert "owner_id" not in food

    assert "Mom's Special Dal" in await names(api, headers, q="special")
    assert "Mom's Special Dal" in await names(api, headers, scope="mine")
    assert "Mom's Special Dal" not in await names(api, headers, scope="global")

    updated = await api.patch(
        f"{URL}/{food['id']}", json={"calories": 120, "brand": "Home"}, headers=headers
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["calories"] == "120.00" or float(updated.json()["calories"]) == 120.0
    assert updated.json()["brand"] == "Home"
    cleared = await api.patch(f"{URL}/{food['id']}", json={"brand": None}, headers=headers)
    assert cleared.json()["brand"] is None

    assert (await api.delete(f"{URL}/{food['id']}", headers=headers)).status_code == 204
    assert (await api.delete(f"{URL}/{food['id']}", headers=headers)).status_code == 204
    assert "Mom's Special Dal" not in await names(api, headers, q="special")
    still = await api.get(f"{URL}/{food['id']}", headers=headers)  # history keeps working
    assert still.status_code == 200 and still.json()["is_archived"] is True


@pytest.mark.parametrize(
    ("change", "code"),
    [
        ({"calories": 900}, "FOOD_ENERGY_INCONSISTENT"),
        ({"protein_g": 80, "carbohydrates_g": 60, "calories": 600}, "FOOD_MACROS_EXCEED_WEIGHT"),
        ({"sugar_g": 50}, "FOOD_SUGAR_EXCEEDS_CARBS"),
    ],
)
async def test_unrealistic_nutrition_is_rejected(
    api: httpx.AsyncClient, change: dict[str, Any], code: str
) -> None:
    headers = await signed_in(api, "a@example.com")
    response = await api.post(URL, json={**MY_FOOD, **change}, headers=headers)
    assert response.status_code == 422
    assert response.json()["error"]["code"] == code
    assert await names(api, headers, scope="mine") == []


@pytest.mark.parametrize(
    "change",
    [
        {"name": "   "},
        {"name": "x" * 256},
        {"calories": -1},
        {"calories": 1001},
        {"serving_size": 0},
        {"grams_per_serving": -5},
        {"protein_g": 101},
        {"owner_id": "00000000-0000-0000-0000-000000000000"},
        {"source": "seed"},
        {"is_archived": True},
    ],
)
async def test_shape_validation_and_unknown_fields_rejected(
    api: httpx.AsyncClient, change: dict[str, Any]
) -> None:
    headers = await signed_in(api, "a@example.com")
    response = await api.post(URL, json={**MY_FOOD, **change}, headers=headers)
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"


async def test_patch_validates_the_merged_result(api: httpx.AsyncClient) -> None:
    headers = await signed_in(api, "a@example.com")
    food = (await api.post(URL, json=MY_FOOD, headers=headers)).json()
    bad = await api.patch(f"{URL}/{food['id']}", json={"calories": 900}, headers=headers)
    assert bad.status_code == 422
    assert bad.json()["error"]["code"] == "FOOD_ENERGY_INCONSISTENT"
    assert float((await api.get(f"{URL}/{food['id']}", headers=headers)).json()["calories"]) == 110
    assert (
        await api.patch(f"{URL}/{food['id']}", json={"name": None}, headers=headers)
    ).status_code == 422


async def test_catalogue_foods_are_read_only(api: httpx.AsyncClient, engine: AsyncEngine) -> None:
    await seed(engine)
    headers = await signed_in(api, "a@example.com")
    item = (await api.get(URL, params={"q": "idli"}, headers=headers)).json()["items"][0]
    for response in (
        await api.patch(f"{URL}/{item['id']}", json={"calories": 1}, headers=headers),
        await api.delete(f"{URL}/{item['id']}", headers=headers),
    ):
        assert response.status_code == 403
        assert response.json()["error"]["code"] == "FOOD_READ_ONLY"
    assert (await api.get(f"{URL}/{item['id']}", headers=headers)).json()["calories"] is not None


async def test_custom_food_limit(api: httpx.AsyncClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("app.services.food_service.MAX_CUSTOM_FOODS_PER_USER", 2)
    headers = await signed_in(api, "a@example.com")
    for i in range(2):
        assert (
            await api.post(URL, json={**MY_FOOD, "name": f"f{i}"}, headers=headers)
        ).status_code == 201
    over = await api.post(URL, json=MY_FOOD, headers=headers)
    assert over.status_code == 409
    assert over.json()["error"]["code"] == "CUSTOM_FOOD_LIMIT_REACHED"


# ------------------------------------------------------------------------------ isolation


async def test_users_cannot_see_or_change_each_others_custom_foods(
    api: httpx.AsyncClient, engine: AsyncEngine
) -> None:
    await seed(engine)
    alice = await signed_in(api, "alice@example.com")
    bob = await signed_in(api, "bob@example.com")
    food = (await api.post(URL, json=MY_FOOD, headers=alice)).json()

    # Bob can't find, read, change or archive it -- and can't tell it exists.
    assert "Mom's Special Dal" not in await names(api, bob, q="special")
    assert "Mom's Special Dal" not in await names(api, bob, scope="mine")
    for response in (
        await api.get(f"{URL}/{food['id']}", headers=bob),
        await api.patch(f"{URL}/{food['id']}", json={"calories": 1}, headers=bob),
        await api.delete(f"{URL}/{food['id']}", headers=bob),
    ):
        assert response.status_code == 404
        assert response.json()["error"]["code"] == "FOOD_NOT_FOUND"

    # Nothing changed for Alice, and Bob's own foods stay his.
    mine = (await api.get(f"{URL}/{food['id']}", headers=alice)).json()
    assert float(mine["calories"]) == 110 and mine["is_archived"] is False
    await api.post(URL, json={**MY_FOOD, "name": "Bob's Dal"}, headers=bob)
    assert "Bob's Dal" not in await names(api, alice, scope="mine")
    assert "Bob's Dal" in await names(api, bob, scope="mine")
    # Both still see the shared catalogue.
    assert "Idli" in await names(api, alice, q="idli") and "Idli" in await names(api, bob, q="idli")


async def test_deleting_a_user_removes_their_foods_but_not_the_catalogue(
    api: httpx.AsyncClient, engine: AsyncEngine
) -> None:
    await seed(engine)
    headers = await signed_in(api, "a@example.com")
    await api.post(URL, json=MY_FOOD, headers=headers)
    async with engine.begin() as connection:
        await connection.execute(text("DELETE FROM users"))
        left = (await connection.execute(text("SELECT count(*) FROM foods"))).scalar_one()
    assert left == len(INDIAN_FOODS)


async def test_concurrent_creates_all_succeed(api: httpx.AsyncClient) -> None:
    headers = await signed_in(api, "a@example.com")
    responses = await asyncio.gather(
        *(api.post(URL, json={**MY_FOOD, "name": f"food {i}"}, headers=headers) for i in range(5))
    )
    assert [r.status_code for r in responses] == [201] * 5
