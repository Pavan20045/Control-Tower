from typing import Annotated

import pytest
from fastapi import Depends
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.core import auth
from app.core.auth import User, require_supervisor
from app.core.config import Settings
from app.core.database import get_db
from app.main import create_app
from app.models.audit import AuditLog

PLANNER = "test-only-planner-" + "P" * 32
SUPPORT = "test-only-support-" + "S" * 32
SUPERVISOR = "test-only-supervisor-" + "V" * 32
ORIGIN = "https://deepfabric-demo.example"


def _hosted(supervisor: str | None = SUPERVISOR) -> Settings:
    return Settings.model_validate(
        {
            "environment": "production",
            "public_demo_read_only": True,
            "cors_origins": [ORIGIN],
            "demo_planner_token": PLANNER,
            "demo_support_token": SUPPORT,
            "demo_supervisor_token": supervisor,
        }
    )


def _headers(token: str) -> dict[str, str]:
    return {"Origin": ORIGIN, "Authorization": f"Bearer {token}", "X-Role": "planner"}


def test_optional_distinct_supervisor_credential(monkeypatch: pytest.MonkeyPatch) -> None:
    config = _hosted(None)
    monkeypatch.setattr(auth, "settings", config)
    client = TestClient(create_app(config), base_url="https://api.example")
    assert client.get("/api/v1/me").json() == {"role": "guest"}
    assert client.get("/api/v1/me", headers=_headers(PLANNER)).json() == {"role": "planner"}
    assert client.get("/api/v1/me", headers=_headers(SUPPORT)).json() == {"role": "support"}
    assert client.post("/api/v1/reviewer-session", headers=_headers(SUPERVISOR)).status_code == 401
    for invalid in (PLANNER, SUPPORT, "", "supervisor-token", "x" * 32 + " "):
        with pytest.raises(ValueError, match="DEMO_SUPERVISOR_TOKEN must be strong and distinct"):
            create_app(_hosted(invalid))


def test_supervisor_session_and_strict_dashboard_dependency(
    monkeypatch: pytest.MonkeyPatch,
    reviewer_session_factory: sessionmaker[Session],
) -> None:
    config = _hosted()
    monkeypatch.setattr(auth, "settings", config)
    app = create_app(config, reviewer_session_factory=reviewer_session_factory)

    @app.post("/supervisor-guard-probe")
    @app.get("/supervisor-guard-probe")
    def guard_probe(user: Annotated[User, Depends(require_supervisor)]) -> dict[str, str]:
        return {"role": user.role.value}

    client = TestClient(app, base_url="https://api.example")
    route = "/supervisor-guard-probe"
    assert client.get(route).status_code == 401
    assert client.get(route, headers=_headers(PLANNER)).status_code == 403
    assert client.get(route, headers=_headers(SUPPORT)).status_code == 403
    assert client.get("/api/v1/me", headers=_headers("supervisor-token")).status_code == 401
    assert (
        client.post(
            "/api/v1/reviewer-session",
            headers={**_headers(SUPERVISOR), "Origin": ORIGIN + ".invalid"},
        ).status_code
        == 403
    )

    signed_in = client.post("/api/v1/reviewer-session", headers=_headers(SUPERVISOR))
    assert signed_in.status_code == 200
    assert signed_in.json() == {"role": "supervisor"}
    cookie = signed_in.headers["Set-Cookie"]
    assert SUPERVISOR not in cookie
    for attr in ("Secure", "HttpOnly", "SameSite=None", "Partitioned"):
        assert attr in cookie
    assert client.get("/api/v1/me").json() == {"role": "supervisor"}
    assert client.get(route).json() == {"role": "supervisor"}
    assert client.post(route).status_code == 403
    assert client.post(route, headers={"Origin": ORIGIN}).json() == {"role": "supervisor"}
    assert client.post(route, headers=_headers(PLANNER)).status_code == 403
    assert client.post(route, headers=_headers(SUPPORT)).status_code == 403
    assert client.delete("/api/v1/reviewer-session", headers={"Origin": ORIGIN}).status_code == 204
    assert client.get(route).status_code == 401


def test_supervisor_inherits_planner_access_and_keeps_audit_identity(
    monkeypatch: pytest.MonkeyPatch, db_session: Session
) -> None:
    config = _hosted()
    monkeypatch.setattr(auth, "settings", config)
    app = create_app(config, reviewer_session_factory=sessionmaker(bind=db_session.get_bind()))
    app.dependency_overrides[get_db] = lambda: db_session
    client = TestClient(app, base_url="https://api.example")
    assert client.post("/api/v1/reviewer-session", headers=_headers(SUPERVISOR)).status_code == 200
    for route in (
        "orders",
        "inventory",
        "receipts",
        "outbound",
        "outbound/shipments",
        "suppliers",
        "purchase-orders",
        "exceptions",
        "audit-logs",
    ):
        response = client.get(f"/api/v1/{route}")
        assert response.status_code == 200, route

    dashboard = "/api/v1/supervisor/dashboard"
    guest = TestClient(app, base_url="https://api.example")
    assert guest.get(dashboard).status_code == 401
    assert client.get(dashboard, headers=_headers(PLANNER)).status_code == 403
    assert client.get(dashboard, headers=_headers(SUPPORT)).status_code == 403
    assert client.get(dashboard).status_code == 200

    cookie_write = {"Origin": ORIGIN, "Idempotency-Key": "supervisor-create-sku"}
    sku_payload = {"sku_code": "SKU-SUP-ROLE", "name": "Supervisor test SKU"}
    assert client.post("/api/v1/skus", json=sku_payload).status_code == 403
    assert (
        client.post(
            "/api/v1/skus",
            json=sku_payload,
            headers={**cookie_write, "Origin": ORIGIN + ".invalid"},
        ).status_code
        == 403
    )
    assert (
        client.post(
            "/api/v1/skus",
            json=sku_payload,
            headers={**_headers(SUPPORT), "Idempotency-Key": "supervisor-create-sku"},
        ).status_code
        == 403
    )
    created = client.post("/api/v1/skus", json=sku_payload, headers=cookie_write)
    assert created.status_code == 201
    replayed = client.post("/api/v1/skus", json=sku_payload, headers=cookie_write)
    assert replayed.status_code == 201
    assert replayed.json() == created.json()
    audits = list(db_session.scalars(select(AuditLog).where(AuditLog.action == "SKU_CREATE")))
    assert len(audits) == 1
    assert audits[0].actor == "supervisor@reviewer.local"
    assert audits[0].role == "supervisor"

    order = client.post(
        "/api/v1/orders",
        json={
            "order_number": "O-SUP-ROLE",
            "customer_name": "Supervisor test customer",
            "priority": "MED",
            "lines": [{"sku_id": created.json()["id"], "requested_qty": 1}],
        },
        headers={**_headers(SUPERVISOR), "Idempotency-Key": "supervisor-create-order"},
    )
    assert order.status_code == 201
    communications = f"/api/v1/orders/{order.json()['id']}/communications"
    message = {"message": "Synthetic test update"}
    assert client.post(communications, json=message, headers=_headers(SUPPORT)).status_code == 403
    saved = client.post(communications, json=message, headers={"Origin": ORIGIN})
    assert saved.status_code == 201
    assert saved.json()["created_by"] == "supervisor@reviewer.local"

    for protected_ai in ("/api/v1/ai/proposals", "/api/v1/ai/interactions"):
        assert client.get(protected_ai, headers=_headers(SUPPORT)).status_code == 403
        assert client.get(protected_ai, headers=_headers(PLANNER)).status_code == 200
        assert client.get(protected_ai).status_code == 200

    note = {"note": "No planning change requested."}
    assert (
        client.post("/api/v1/ai/proposals", json=note, headers=_headers(SUPPORT)).status_code == 403
    )
    proposal = client.post(
        "/api/v1/ai/proposals",
        json=note,
        headers={"Origin": ORIGIN, "Idempotency-Key": "supervisor-create-proposal"},
    )
    assert proposal.status_code == 201
    assert proposal.json()["created_by"] == "supervisor@reviewer.local"
