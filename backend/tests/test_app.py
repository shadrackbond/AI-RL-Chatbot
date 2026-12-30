"""Check the health contract, origin boundary and invalid configuration."""

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from pydantic_settings import SettingsError

from app.config import Settings
from app.main import create_app


@pytest.fixture
def client():
    settings = Settings(_env_file=None, cors_origins=["http://localhost:3000"])
    with TestClient(create_app(settings)) as test_client:
        yield test_client


def test_health_contract(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "service": "ccri-chatbot-api"}
    assert response.headers["cache-control"] == "no-store"


@pytest.mark.parametrize(
    ("origin", "allowed"),
    [("http://localhost:3000", True), ("https://untrusted.example", False)],
)
def test_cors_preflight(client, origin, allowed):
    response = client.options(
        "/health",
        headers={"Origin": origin, "Access-Control-Request-Method": "GET"},
    )
    assert response.status_code == (200 if allowed else 400)
    assert response.headers.get("access-control-allow-origin") == (origin if allowed else None)


def test_health_can_be_read_by_allowed_origin(client):
    response = client.get("/health", headers={"Origin": "http://localhost:3000"})
    assert response.headers["access-control-allow-origin"] == "http://localhost:3000"
    assert "access-control-allow-credentials" not in response.headers


@pytest.mark.parametrize(
    "origins",
    [[], ["*"], ["ftp://localhost"], ["http://localhost/path"], ["http://user:pass@localhost"]],
)
def test_invalid_origins_rejected(origins):
    with pytest.raises(ValidationError):
        Settings(_env_file=None, cors_origins=origins)


def test_environment_overrides_dotenv(monkeypatch, tmp_path):
    dotenv = tmp_path / ".env"
    dotenv.write_text('CCRI_CORS_ORIGINS=["http://localhost:4000"]\n')
    monkeypatch.setenv("CCRI_CORS_ORIGINS", '["http://127.0.0.1:3000"]')
    settings = Settings(_env_file=dotenv)
    assert str(settings.cors_origins[0]) == "http://127.0.0.1:3000/"


def test_malformed_environment_fails_fast(monkeypatch):
    monkeypatch.setenv("CCRI_CORS_ORIGINS", "not-json")
    with pytest.raises(SettingsError):
        Settings(_env_file=None)
