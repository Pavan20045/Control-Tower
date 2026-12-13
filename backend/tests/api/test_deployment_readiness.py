from datetime import datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import QueuePool

from app.core import auth, reviewer_sessions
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
        "demo_supervisor_token": None,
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
        assert res.headers.get("access-control-allow-credentials") == "true"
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


@pytest.mark.parametrize(("token", "role"), [(PLANNER, "planner"), (SUPPORT, "support")])
def test_reviewer_session_refresh_and_logout(
    monkeypatch: pytest.MonkeyPatch,
    token: str,
    role: str,
    reviewer_session_factory: sessionmaker[Session],
) -> None:
    config = hosted(public_demo_read_only=True)
    monkeypatch.setattr(auth, "settings", config)
    client = TestClient(
        create_app(config, reviewer_session_factory=reviewer_session_factory),
        base_url="https://api.example",
    )
    assert client.get("/api/v1/me").json() == {"role": "guest"}
    headers = {"Authorization": f"Bearer {token}", "Origin": ORIGIN}
    login = client.post("/api/v1/reviewer-session", headers=headers)
    assert login.status_code == 200
    assert login.headers["Cache-Control"] == "no-store"
    cookie = login.headers["Set-Cookie"]
    for attribute in ("Secure", "HttpOnly", "SameSite=None", "Partitioned", "Path=/"):
        assert attribute in cookie
    assert token not in cookie and token not in login.text and "Domain=" not in cookie
    me = client.get("/api/v1/me", headers={"Origin": ORIGIN})
    assert me.json() == {"role": role}
    assert me.headers["Cache-Control"] == "no-store"
    assert "Location" not in me.headers
    assert client.get("/api/v1/me", headers={"Authorization": "Bearer invalid"}).status_code == 401

    # Cookie-backed mutations require an exact origin; Support cannot elevate its role.
    for origin in ("https://foreign.example", None):
        unsafe_headers = {"Origin": origin} if origin is not None else {}
        assert client.post("/api/v1/inventory/adjust", headers=unsafe_headers).status_code == 403
        assert client.delete("/api/v1/reviewer-session", headers=unsafe_headers).status_code == 403
    if role == "support":
        assert (
            client.post("/api/v1/inventory/adjust", headers={"Origin": ORIGIN}).status_code == 403
        )

    logout = client.delete("/api/v1/reviewer-session", headers={"Origin": ORIGIN})
    assert logout.status_code == 204
    assert "Max-Age=0" in logout.headers["Set-Cookie"]
    assert "Partitioned" in logout.headers["Set-Cookie"]
    assert client.get("/api/v1/me").json() == {"role": "guest"}
    assert client.get("/api/v1/me", headers={"Cookie": cookie.split(";")[0]}).status_code == 401


def test_reviewer_sessions_fail_closed_on_bad_credential_origin_and_expiry(
    monkeypatch: pytest.MonkeyPatch,
    reviewer_session_factory: sessionmaker[Session],
) -> None:
    config = hosted(public_demo_read_only=True)
    monkeypatch.setattr(auth, "settings", config)
    client = TestClient(
        create_app(config, reviewer_session_factory=reviewer_session_factory),
        base_url="https://api.example",
    )
    clock = datetime(2026, 12, 13, 9, 0)
    monkeypatch.setattr(reviewer_sessions, "now_utc", lambda: clock)
    for origin, credential, status in (
        (ORIGIN, "planner-token", 401),
        (ORIGIN + ".invalid", PLANNER, 403),
        (ORIGIN, PLANNER, 200),
    ):
        login = client.post(
            "/api/v1/reviewer-session",
            headers={"Origin": origin, "Authorization": f"Bearer {credential}"},
        )
        assert login.status_code == status
        assert ("Set-Cookie" in login.headers) == (status == 200)
    clock += timedelta(seconds=reviewer_sessions.SESSION_TTL_SECONDS)
    assert client.get("/api/v1/me").status_code == 401
    assert client.get("/api/v1/suppliers").status_code == 401


@pytest.mark.parametrize("role", ["planner", "supervisor"])
def test_opted_in_demo_short_password_is_only_for_browser_sessions(
    monkeypatch: pytest.MonkeyPatch,
    role: str,
    reviewer_session_factory: sessionmaker[Session],
) -> None:
    password = "demo-test-" + role[:1]
    config = hosted(
        public_demo_read_only=True,
        allow_short_demo_passwords=True,
        **{f"demo_{role}_token": password},
    )
    monkeypatch.setattr(auth, "settings", config)
    client = TestClient(
        create_app(config, reviewer_session_factory=reviewer_session_factory),
        base_url="https://api.example",
    )
    headers = {"Origin": ORIGIN, "Authorization": f"Bearer {password}"}
    assert client.get("/api/v1/me", headers=headers).status_code == 401
    other = "supervisor" if role == "planner" else "planner"
    assert client.post(f"/api/v1/reviewer-session?role={other}", headers=headers).status_code == 401
    assert client.get("/api/v1/me").json() == {"role": "guest"}
    signed_in = client.post(f"/api/v1/reviewer-session?role={role}", headers=headers)
    assert signed_in.json() == {"role": role}
    assert "Secure" in signed_in.headers["Set-Cookie"]
    assert client.get("/api/v1/me").json() == {"role": role}


@pytest.mark.parametrize(
    "overrides",
    [
        {"public_demo_read_only": True, "demo_planner_token": "fixture-weak"},
        {"allow_short_demo_passwords": True, "demo_supervisor_token": "fixture-weak"},
        {
            "public_demo_read_only": True,
            "allow_short_demo_passwords": True,
            "demo_support_token": "fixture-weak",
        },
        {
            "public_demo_read_only": True,
            "allow_short_demo_passwords": True,
            "demo_planner_token": "fixture-weak",
            "demo_supervisor_token": "fixture-weak",
        },
    ],
)
def test_demo_exception_does_not_weaken_other_credentials(overrides: dict[str, object]) -> None:
    with pytest.raises(ValueError, match="distinct"):
        create_app(hosted(**overrides))
