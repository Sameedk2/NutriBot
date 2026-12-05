"""A stand-in for Google: signs real RS256 ID tokens, serves a JWKS and a token endpoint.

It plugs in at the HTTP transport (``httpx.MockTransport``), so the production verification,
JWKS parsing, caching and code-exchange code all run unmodified.
"""

import base64
import hashlib
import json
import secrets
import time
from typing import Any
from urllib.parse import parse_qs

import httpx
import jwt
from cryptography.hazmat.primitives.asymmetric import rsa

MISSING: Any = object()  # pass as a claim value to remove that claim from the token

_KEYS: dict[str, rsa.RSAPrivateKey] = {}


def private_key(name: str) -> rsa.RSAPrivateKey:
    """RSA key generation is slow, so keys are generated once per test session."""
    if name not in _KEYS:
        _KEYS[name] = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    return _KEYS[name]


def b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


class FakeGoogle:
    def __init__(
        self, client_id: str, client_secret: str = "g-secret", redirect_uri: str = ""
    ) -> None:
        self.client_id = client_id
        self.client_secret = client_secret
        self.redirect_uri = redirect_uri
        self.signing_key = "google-key-1"
        self.published: set[str] = {"google-key-1"}
        self.jwks_requests = 0
        self.jwks_status = 200
        self.token_requests: list[dict[str, str]] = []
        self.token_status_override: int | None = None
        self._codes: dict[str, dict[str, Any]] = {}

    # ------------------------------------------------------------------ tokens

    def make_id_token(
        self, *, key_name: str | None = None, kid: str | None = None, **claims: Any
    ) -> str:
        now = int(time.time())
        payload: dict[str, Any] = {
            "iss": "https://accounts.google.com",
            "aud": self.client_id,
            "azp": self.client_id,
            "sub": "google-sub-1",
            "email": "alice@gmail.com",
            "email_verified": True,
            "name": "Alice Example",
            "picture": "https://lh3.googleusercontent.example/alice.png",
            "iat": now,
            "exp": now + 3600,
        }
        for name, value in claims.items():
            if value is MISSING:
                payload.pop(name, None)
            else:
                payload[name] = value
        key_name = key_name or self.signing_key
        return jwt.encode(
            payload, private_key(key_name), algorithm="RS256", headers={"kid": kid or key_name}
        )

    def make_hs256_confusion_token(self, **claims: Any) -> str:
        """The classic attack: HMAC-sign with the *public* key as the secret."""
        from cryptography.hazmat.primitives import serialization

        public_pem = (
            private_key(self.signing_key)
            .public_key()
            .public_bytes(
                serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo
            )
        )
        now = int(time.time())
        payload = {
            "iss": "https://accounts.google.com",
            "aud": self.client_id,
            "sub": "attacker",
            "email": "victim@gmail.com",
            "email_verified": True,
            "iat": now,
            "exp": now + 3600,
            **claims,
        }
        header = b64url(
            json.dumps({"alg": "HS256", "typ": "JWT", "kid": self.signing_key}).encode()
        )
        body = b64url(json.dumps(payload).encode())
        import hmac

        signature = hmac.new(public_pem, f"{header}.{body}".encode(), hashlib.sha256).digest()
        return f"{header}.{body}.{b64url(signature)}"

    # ------------------------------------------------------------------ authorization codes

    def issue_code(self, *, nonce: str, code_challenge: str, **claims: Any) -> str:
        code = secrets.token_urlsafe(24)
        self._codes[code] = {"nonce": nonce, "challenge": code_challenge, "claims": claims}
        return code

    # ------------------------------------------------------------------ HTTP plumbing

    def _jwks(self) -> dict[str, Any]:
        keys = []
        for name in sorted(self.published):
            jwk = json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(private_key(name).public_key()))
            jwk.update({"kid": name, "alg": "RS256", "use": "sig"})
            keys.append(jwk)
        return {"keys": keys}

    def _token_endpoint(self, request: httpx.Request) -> httpx.Response:
        form = {k: v[0] for k, v in parse_qs(request.content.decode()).items()}
        self.token_requests.append(form)
        if self.token_status_override:
            return httpx.Response(self.token_status_override, json={"error": "server_error"})

        def reject(reason: str) -> httpx.Response:
            return httpx.Response(400, json={"error": reason, "error_description": "SECRET-DETAIL"})

        if form.get("grant_type") != "authorization_code":
            return reject("unsupported_grant_type")
        if (
            form.get("client_id") != self.client_id
            or form.get("client_secret") != self.client_secret
        ):
            return reject("invalid_client")
        if form.get("redirect_uri") != self.redirect_uri:
            return reject("redirect_uri_mismatch")
        grant = self._codes.pop(form.get("code", ""), None)  # codes are single-use
        if grant is None:
            return reject("invalid_grant")
        expected = b64url(hashlib.sha256(form.get("code_verifier", "").encode()).digest())
        if expected != grant["challenge"]:
            return reject("invalid_grant")
        id_token = self.make_id_token(nonce=grant["nonce"], **grant["claims"])
        return httpx.Response(200, json={"access_token": "ya29.unused", "id_token": id_token})

    def handler(self, request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/certs"):
            self.jwks_requests += 1
            if self.jwks_status != 200:
                return httpx.Response(self.jwks_status, text="nope")
            return httpx.Response(200, json=self._jwks())
        if request.url.path.endswith("/token"):
            return self._token_endpoint(request)
        return httpx.Response(404)

    def http_client(self) -> httpx.AsyncClient:
        return httpx.AsyncClient(transport=httpx.MockTransport(self.handler))
