import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy.pool import QueuePool

from app.core import auth
from app.core.config import Settings
from app.core.database import build_engine
from app.main import create_app

PLANNER = "test-only-planner-" + "P" * 32
SUPPORT = "test-only-support-" + "S" * 32
ORIGIN = "https://deepfabric-demo.example"


def hosted(**kwargs: object) -> Settings:
    args = {
        "environment": "production",
        "cors_origins": [ORIGIN],
        "demo_planner_token": PLANNER,
        "demo_support_token": SUPPORT,
        **kwargs,
    }
    return Settings.model_validate(args)


def test_production_credentials_and_server_roles(monkeypatch: pytest.MonkeyPatch) -> None:
    config = hosted()
    monkeypatch.setattr(auth, "settings", config)
    client = TestClient(create_app(config))
    for value in ("", "planner-token", "support-token", "x" * 48, "é" * 48):
        response = client.get(
            "/api/v1/me", headers={b"authorization": f"Bearer {value}".encode("latin-1")}
        )
        assert response.status_code == 401
    for token, role in ((PLANNER, "planner"), (SUPPORT, "support")):
        res = client.get(
            "/api/v1/me", headers={"Authorization": f"Bearer {token}", "X-Role": "planner"}
        )
        assert res.status_code == 200
        assert res.json() == {"role": role}
        assert res.headers["Cache-Control"] == "no-store"
    blocked = client.post(
        "/api/v1/inventory/adjust",
        headers={"Authorization": f"Bearer {SUPPORT}", "X-Role": "planner"},
    )
    assert blocked.status_code == 403


def test_closed_on_missing_duplicate_or_legacy_configuration() -> None:
    for overrides in (
        {"demo_support_token": None},
        {"demo_support_token": PLANNER},
        {"demo_support_token": "support-token"},
    ):
        with pytest.raises(ValueError, match="distinct strong reviewer credentials"):
            create_app(hosted(**overrides))
    with pytest.raises(ValueError, match="distinct strong reviewer credentials"):
        create_app(Settings(environment="development", render=True))
    assert not hosted(environment="development", render=True).local_demo


def test_local_demo_role_switch_still_available(monkeypatch: pytest.MonkeyPatch) -> None:
    config = Settings(environment="development", render=False)
    monkeypatch.setattr(auth, "settings", config)
    client = TestClient(create_app(config))
    for role in ("planner", "support"):
        res = client.get("/api/v1/me", headers={"Authorization": f"Bearer {role}-token"})
        assert res.json() == {"role": role}


def test_production_preflight_exact_origin_only() -> None:
    client = TestClient(create_app(hosted()))
    for origin, status in (
        (ORIGIN, 200),
        (ORIGIN + ".invalid", 400),
        ("http://localhost:5173", 400),
    ):
        res = client.options(
            "/api/v1/orders",
            headers={
                "Origin": origin,
                "Access-Control-Request-Method": "POST",
                "Access-Control-Request-Headers": "Authorization,Idempotency-Key",
            },
        )
        assert res.status_code == status
        assert res.headers.get("access-control-allow-origin") == (origin if status == 200 else None)
        assert "access-control-allow-credentials" not in res.headers
    with pytest.raises(ValidationError, match="exact origins"):
        hosted(cors_origins=["*"])
    with pytest.raises(ValidationError, match="exact origins"):
        hosted(cors_origins=[ORIGIN + "/orders"])


def test_development_cors_keeps_localhost() -> None:
    client = TestClient(create_app(Settings(environment="development", render=False)))
    res = client.options(
        "/api/v1/orders",
        headers={"Origin": "http://localhost:5173", "Access-Control-Request-Method": "GET"},
    )
    assert res.status_code == 200


def test_pool_defaults_and_hosted_overrides(monkeypatch: pytest.MonkeyPatch) -> None:
    for key in ("APP_DB_POOL_SIZE", "APP_DB_MAX_OVERFLOW", "APP_DB_POOL_TIMEOUT"):
        monkeypatch.delenv(key, raising=False)
    assert Settings().app_db_pool_size == 5
    assert Settings().app_db_max_overflow == 10
    assert Settings().app_db_pool_timeout == 30
    monkeypatch.setenv("APP_DB_POOL_SIZE", "3")
    monkeypatch.setenv("APP_DB_MAX_OVERFLOW", "0")
    monkeypatch.setenv("APP_DB_POOL_TIMEOUT", "10")
    config = Settings()
    assert (config.app_db_pool_size, config.app_db_max_overflow, config.app_db_pool_timeout) == (
        3,
        0,
        10,
    )
    engine = build_engine(config)
    try:
        assert isinstance(engine.pool, QueuePool)
        assert engine.pool.size() == 3
        assert engine.pool.timeout() == 10
        assert engine.pool._max_overflow == 0
    finally:
        engine.dispose()
