import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session
from test_supervisor_dashboard import _order, _post, _sku
from test_supervisor_dashboard import supervisor_client as supervisor_client

from app.core.auth import Role, User, require_supervisor
from app.core.clock import business_date, now_utc
from app.core.config import settings
from app.main import app
from app.models.ai import AiFeature, AiInteraction
from app.models.orders import Order, Shipment
from app.models.supervisor_report_audit import SupervisorReportAudit
from app.services import supervisor_report
from app.services.idempotency import run_idempotent

ROUTE = "/api/v1/supervisor/reports"
HEADERS = {"Idempotency-Key": "report-test"}


def test_report_authorization_and_period_validation(client: TestClient) -> None:
    assert client.post(ROUTE, headers=HEADERS, json={}).status_code == 401
    for role in ("planner", "support"):
        assert (
            client.post(
                ROUTE, headers={**HEADERS, "Authorization": f"Bearer {role}-token"}, json={}
            ).status_code
            == 403
        )
    app.dependency_overrides[require_supervisor] = lambda: User(
        username="report-supervisor", role=Role.SUPERVISOR
    )
    assert client.post(ROUTE, headers=HEADERS, json={"period": "custom"}).status_code == 422


def test_report_mock_scope_period_idempotency_and_no_operational_writes(
    supervisor_client: TestClient, db_session: Session
) -> None:
    client = supervisor_client
    location = _post(client, "/locations", {"code": "RPT", "name": "Report DC"}, "rpt")
    sku = _sku(client, "RPT-EACH", "each")
    _order(client, "RPT-OPEN", sku, 9, "HIGH")
    planned = _post(
        client,
        "/receipts",
        {
            "receipt_code": "RPT-IN",
            "sku_id": sku,
            "location_id": location["id"],
            "quantity": 4,
            "expected_arrival_time": now_utc().isoformat(),
        },
        "rpt-receipt",
    )
    _post(client, f"/receipts/{planned['id']}/receive", {"version": planned["version"]}, "receive")
    today = business_date(now_utc())
    result = client.post(
        ROUTE,
        headers=HEADERS,
        json={"period": "custom", "date_from": str(today), "date_to": str(today)},
    )
    assert result.status_code == 200, result.text
    payload = result.json()
    assert payload["source"] == "mock"
    assert payload["date_from"] == payload["date_to"] == str(today)
    assert payload["snapshot"]["kpis"]["active_orders"] == 1
    assert payload["snapshot"]["kpis"]["completed_shipments"] == 0
    assert payload["inbound"]["received_count"] == 1
    assert payload["inbound"]["received_by_uom"] == [{"uom": "each", "qty": 4}]
    assert payload["inbound"]["receipts"][0]["link"].endswith(f"receipt_id={planned['id']}")
    assert payload["evidence"]["issues"][0]["evidence_refs"]
    assert payload["recommendations"][0]["tradeoff"]
    assert (
        client.post(
            ROUTE,
            headers=HEADERS,
            json={"period": "custom", "date_from": str(today), "date_to": str(today)},
        ).json()
        == payload
    )
    assert client.post(ROUTE, headers=HEADERS, json={"period": "monthly"}).status_code == 422
    yesterday = today - timedelta(days=1)
    data = client.post(
        ROUTE,
        headers={"Idempotency-Key": "rpt-past"},
        json={"period": "custom", "date_from": str(yesterday), "date_to": str(yesterday)},
    ).json()
    assert data["snapshot"]["kpis"]["active_orders"] == 1
    assert data["inbound"]["received_count"] == 0
    assert data["snapshot"]["charts"]["history"] == []
    assert db_session.scalar(select(func.count()).select_from(Order)) == 1
    assert db_session.scalar(select(func.count()).select_from(Shipment)) == 0
    logs = db_session.scalars(select(SupervisorReportAudit)).all()
    assert len(logs) == 2
    assert all(item.provider == "mock" and item.input_facts for item in logs)


def test_live_report_has_validated_ordering_and_never_renders_provider_facts(
    supervisor_client: TestClient, monkeypatch: pytest.MonkeyPatch, db_session: Session
) -> None:
    class Provider:
        calls = 0
        credential_used = "secondary"

        def complete(self, system_prompt: str, user_prompt: str) -> str:
            import json

            self.calls += 1
            ids = [row["id"] for row in json.loads(user_prompt)["recommendations"]]
            value: dict[str, Any] = {"emphasis": "risk", "recommendation_ids": ids[::-1]}
            if self.calls > 1:
                value["executive_summary"] = "99 deceptive shipped units"
            return json.dumps(value)

    mock = Provider()
    monkeypatch.setattr(settings, "ai_provider", "openai")
    monkeypatch.setattr(
        settings, "ai_base_url", "https://generativelanguage.googleapis.com/v1beta/openai"
    )
    monkeypatch.setattr(supervisor_report, "get_ai_provider", lambda: mock)
    sku = _sku(supervisor_client, "LIVE-RPT", "box")
    _order(supervisor_client, "ORD-RPT", sku, 4, "HIGH")
    first = supervisor_client.post(ROUTE, headers=HEADERS, json={})
    assert first.status_code == 200, first.text
    live = first.json()
    assert live["source"] == "gemini"
    priorities = [item["id"] for item in live["snapshot"]["issues"]["items"]]
    assert [item["issue_id"] for item in live["recommendations"]] == priorities[::-1]
    assert supervisor_client.post(ROUTE, headers=HEADERS, json={}).json() == live
    response = supervisor_client.post(ROUTE, headers={"Idempotency-Key": "malformed"}, json={})
    assert response.status_code == 200, response.text
    fallback = response.json()
    assert fallback["source"] == "rules"
    assert fallback["notice"]
    assert mock.calls == 2
    assert "deceptive" not in response.text
    logs = db_session.scalars(
        select(SupervisorReportAudit).order_by(SupervisorReportAudit.id)
    ).all()
    assert len(logs) == 2
    assert logs[0].parsed_output["credential_route"] == "secondary"
    assert logs[1].parsed_output["credential_route"] == "fallback"
    assert logs[1].error == "ValidationError"
    assert "deceptive" not in str(logs[1].parsed_output)


def test_supervisor_report_is_private_to_the_report_workflow(
    supervisor_client: TestClient, db_session: Session
) -> None:
    db_session.add(
        AiInteraction(
            feature=AiFeature.PLANNER_NOTE,
            provider="mock",
            model="mock",
            prompt_version="test",
            input_text="ordinary planner history",
            latency_ms=1,
            actor="planner@controltower.local",
        )
    )
    db_session.commit()
    assert supervisor_client.post(ROUTE, headers=HEADERS, json={}).status_code == 200
    report = db_session.scalar(select(SupervisorReportAudit))
    assert report is not None and report.actor == "test-supervisor"
    assert report.input_facts and report.parsed_output
    interactions = "/api/v1/ai/interactions"
    planner = supervisor_client.get(interactions, headers={"Authorization": "Bearer planner-token"})
    assert planner.status_code == 200
    assert [item["input_text"] for item in planner.json()] == ["ordinary planner history"]
    support = supervisor_client.get(interactions, headers={"Authorization": "Bearer support-token"})
    assert support.status_code == 403


def test_two_concurrent_duplicates_run_external_action_once(test_engine: Engine) -> None:
    ready = threading.Event()
    both_started = threading.Event()
    calls = []

    def request(is_original: bool) -> bytes:
        with Session(test_engine) as db:
            if not is_original:
                assert ready.wait(10)
                both_started.set()

            def expensive() -> dict[str, Any]:
                calls.append(1)
                ready.set()
                assert both_started.wait(10)
                return {"outcome": "success"}

            response = run_idempotent(
                db,
                "concurrent-report",
                "POST /api/v1/supervisor/reports",
                {"period": "daily"},
                200,
                expensive,
                reserve_before_action=True,
            )
            return bytes(response.body)

    with ThreadPoolExecutor(2) as workers:
        original = workers.submit(request, True)
        duplicate = workers.submit(request, False)
        assert original.result(timeout=20) == duplicate.result(timeout=20)
    assert len(calls) == 1
