from typing import Any

import httpx

PASSWORD = "correct horse battery"
NEW_PASSWORD = "another sturdy passphrase"


def bearer(access_token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {access_token}"}


async def register(
    api: httpx.AsyncClient,
    email: str = "alice@example.com",
    password: str = PASSWORD,
    **extra: Any,
) -> dict[str, Any]:
    response = await api.post(
        "/api/v1/auth/register", json={"email": email, "password": password, **extra}
    )
    assert response.status_code == 201, response.text
    body: dict[str, Any] = response.json()
    return body


async def login(
    api: httpx.AsyncClient, email: str = "alice@example.com", password: str = PASSWORD
) -> dict[str, Any]:
    response = await api.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert response.status_code == 200, response.text
    body: dict[str, Any] = response.json()
    return body
