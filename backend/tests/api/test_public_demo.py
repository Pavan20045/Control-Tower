import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import get_db
from app.main import create_app


def test_public_demo_is_explicit_and_read_only(
    db_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(settings, "environment", "production")
    monkeypatch.setattr(settings, "demo_planner_token", SecretStr("p" * 40))
    monkeypatch.setattr(settings, "demo_support_token", SecretStr("s" * 40))
    monkeypatch.setattr(settings, "public_demo_read_only", True)
    app = create_app()
    app.dependency_overrides[get_db] = lambda: db_session
    planner = {"Authorization": "Bearer " + "p" * 40}
    support = {"Authorization": "Bearer " + "s" * 40}
    invalid = {"Authorization": "Bearer planner-token"}
    with TestClient(app) as c:
        assert c.get("/api/v1/me").json() == {"role": "guest"}
        assert c.get("/api/v1/me", headers=planner).json() == {"role": "planner"}
        assert c.get("/api/v1/me", headers=support).json() == {"role": "support"}
        assert c.get("/api/v1/me", headers=invalid).status_code == 401
        for endpoint in (
            "/orders",
            "/skus",
            "/locations",
            "/inventory",
            "/receipts",
            "/exceptions",
        ):
            assert c.get("/api/v1" + endpoint).status_code == 200
            assert c.get("/api/v1" + endpoint, headers=invalid).status_code == 401
        for endpoint in (
            "/suppliers",
            "/purchase-orders",
            "/audit-logs",
            "/orders/1/communications",
            "/ai/interactions",
            "/ai/proposals",
        ):
            assert c.get("/api/v1" + endpoint).status_code == 401
        for endpoint in (
            "/ai/shortage-insights",
            "/ai/orders/1/customer-message",
            "/ai/orders/1/exception-summary",
            "/orders/1/communications",
        ):
            assert c.post("/api/v1" + endpoint, json={"message": "test"}).status_code == 401

        assert c.get("/api/v1/orders/1/communications", headers=support).status_code == 200
        for flag in (True, False):
            monkeypatch.setattr(settings, "public_demo_read_only", flag)
            assert (
                c.post(
                    "/api/v1/orders/1/communications",
                    headers=support,
                    json={
                        "message": "A synthetic example that must not be saved by hosted Support."
                    },
                ).status_code
                == 403
            )
        monkeypatch.setattr(settings, "public_demo_read_only", True)

        assert c.post("/api/v1/ai/shortage-insights", headers=support).status_code == 200
        assert c.post("/api/v1/orders", headers=support, json={}).status_code == 403
        assert c.post("/api/v1/orders", json={}).status_code == 401
        assert c.patch("/api/v1/orders/1", json={}).status_code == 401
        assert c.delete("/api/v1/orders/1/lines/1").status_code == 401

        monkeypatch.setattr(settings, "public_demo_read_only", False)
        assert c.get("/api/v1/me").status_code == 401
        assert c.get("/api/v1/orders").status_code == 401
