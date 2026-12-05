import pytest
from pydantic import ValidationError

from app.core.config import Settings

BASE = {
    "database_url": "postgresql+asyncpg://u:p@localhost/db",
    "redis_url": "redis://localhost:6379/0",
}


def make(**overrides: object) -> Settings:
    return Settings(_env_file=None, **{**BASE, **overrides})  # type: ignore[arg-type]


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ("JWT_SECRET_KEY", "APP_ENV", "CORS_ORIGINS", "ALLOWED_HOSTS", "TRUSTED_PROXIES"):
        monkeypatch.delenv(name, raising=False)


def test_development_generates_ephemeral_secret_when_missing() -> None:
    first = make(app_env="development").jwt_secret_key.get_secret_value()
    second = make(app_env="development").jwt_secret_key.get_secret_value()
    assert len(first) >= 32
    assert first != second


@pytest.mark.parametrize("env", ["staging", "production"])
def test_non_local_environment_requires_strong_secret(env: str) -> None:
    with pytest.raises(ValidationError):
        make(app_env=env)
    with pytest.raises(ValidationError):
        make(app_env=env, jwt_secret_key="too-short")
    valid = make(
        app_env=env,
        jwt_secret_key="s" * 40,
        email_backend="smtp",
        smtp_host="smtp.example.com",
        allowed_hosts=["api.example.com"],
    )
    assert valid.jwt_secret_key.get_secret_value() == "s" * 40


def test_cors_origins_parsed_from_comma_separated_string() -> None:
    parsed = make(cors_origins="http://a.test, http://b.test,,")
    assert parsed.cors_origins == ["http://a.test", "http://b.test"]


def test_cors_wildcard_rejected() -> None:
    with pytest.raises(ValidationError):
        make(cors_origins="*")


def test_log_level_validated_and_normalised() -> None:
    assert make(log_level="debug").log_level == "DEBUG"
    with pytest.raises(ValidationError):
        make(log_level="loud")


def test_secrets_not_exposed_in_repr() -> None:
    settings = make(jwt_secret_key="supersecret" * 5, google_client_secret="g-secret")
    assert "supersecret" not in repr(settings)
    assert "g-secret" not in repr(settings)


def test_production_requires_explicit_allowed_hosts() -> None:
    prod = {
        "app_env": "production",
        "jwt_secret_key": "k" * 48,
        "email_backend": "smtp",
        "smtp_host": "smtp.example.com",
    }
    with pytest.raises(ValidationError, match="ALLOWED_HOSTS"):
        make(**prod)
    assert make(**prod, allowed_hosts="api.example.com, www.example.com").allowed_hosts == [
        "api.example.com",
        "www.example.com",
    ]


def test_wildcard_allowed_host_is_rejected() -> None:
    with pytest.raises(ValidationError):
        make(allowed_hosts=["*"])


@pytest.mark.parametrize("entry", ["not-an-ip", "0.0.0.0/0", "::/0"])
def test_bad_or_overbroad_trusted_proxy_is_rejected(entry: str) -> None:
    with pytest.raises(ValidationError):
        make(trusted_proxies=[entry])


def test_trusted_proxies_accept_ips_and_cidrs_from_csv() -> None:
    assert make(trusted_proxies="10.0.0.0/8, 192.168.1.5").trusted_proxies == [
        "10.0.0.0/8",
        "192.168.1.5",
    ]
