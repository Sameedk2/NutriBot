"""A local stand-in for Google's OAuth endpoints, for browser testing of the sign-in flow.

It reuses the test-suite's FakeGoogle (real RS256 ID tokens, JWKS, PKCE-checking token endpoint)
and adds an /authorize page, so the whole redirect flow can run in a real browser without Google
credentials. DEVELOPMENT/TEST TOOL ONLY: it proves NutriBot's side of the flow, not Google's.

    uv run python tools/fake_google_server.py --port 9099 \
        --client-id nutribot-e2e.apps.googleusercontent.com --redirect-uri http://localhost:5173/auth/google/callback

Point the API at it with GOOGLE_AUTHORIZATION_URL / GOOGLE_TOKEN_URL / GOOGLE_JWKS_URL.
"""

import argparse
import html
import sys
from pathlib import Path
from urllib.parse import urlencode

import httpx
import uvicorn
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import HTMLResponse, RedirectResponse, Response
from starlette.routing import Route

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from tests.fake_google import FakeGoogle  # noqa: E402

ACCOUNTS = {
    "alice": {"sub": "google-sub-alice", "email": "alice.google@example.com", "name": "Alice Example", "email_verified": True},
    "unverified": {"sub": "google-sub-unv", "email": "unverified@example.com", "name": "Una Verified", "email_verified": False},
}


def build_app(fake: FakeGoogle) -> Starlette:
    async def authorize(request: Request) -> Response:
        q = dict(request.query_params)
        if q.get("client_id") != fake.client_id or q.get("redirect_uri") != fake.redirect_uri:
            return HTMLResponse("<h1>Error 400: invalid_request</h1>", status_code=400)
        if request.method == "POST":
            from urllib.parse import parse_qs
            form = {k: v[0] for k, v in parse_qs((await request.body()).decode()).items()}
            choice = str(form.get("account", ""))
            back = {"state": q.get("state", "")}
            if choice == "cancel" or choice not in ACCOUNTS:
                back["error"] = "access_denied"
            else:
                back["code"] = fake.issue_code(
                    nonce=q.get("nonce", ""), code_challenge=q.get("code_challenge", ""), **ACCOUNTS[choice]
                )
            return RedirectResponse(f"{fake.redirect_uri}?{urlencode(back)}", status_code=303)
        buttons = "".join(
            f'<button name="account" value="{k}">{html.escape(a["name"])} &lt;{html.escape(a["email"])}&gt;</button>'
            for k, a in ACCOUNTS.items()
        )
        return HTMLResponse(
            f"<!doctype html><title>Choose an account</title><h1>Choose an account</h1>"
            f"<p>to continue to NutriBot (fake Google, test only)</p>"
            f'<form method="post">{buttons}<button name="account" value="cancel">Cancel</button></form>'
        )

    async def passthrough(request: Request) -> Response:
        body = await request.body()
        upstream = fake.handler(httpx.Request(request.method, str(request.url), content=body))
        return Response(upstream.content, status_code=upstream.status_code, media_type="application/json")

    return Starlette(
        routes=[
            Route("/authorize", authorize, methods=["GET", "POST"]),
            Route("/token", passthrough, methods=["POST"]),
            Route("/certs", passthrough, methods=["GET"]),
        ]
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=9099)
    parser.add_argument("--client-id", required=True)
    parser.add_argument("--client-secret", default="g-secret")
    parser.add_argument("--redirect-uri", required=True)
    args = parser.parse_args()
    fake = FakeGoogle(args.client_id, args.client_secret, redirect_uri=args.redirect_uri)
    uvicorn.run(build_app(fake), host="127.0.0.1", port=args.port, log_level="warning")
