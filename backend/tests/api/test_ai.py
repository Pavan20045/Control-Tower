import contextlib
import json
from datetime import datetime, timedelta
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.provider import ProviderTransientError
from app.ai.resilience import CircuitBreaker, TokenBucketLimiter, call_with_retry
from app.core.clock import now_utc
from app.core.errors import RateLimitError, ServiceUnavailableError
from app.models.ai import AiDecision, AiInteraction
from app.models.audit import AuditLog
from app.models.orders import Order
from app.models.supply import Receipt

PLANNER = {"Authorization": "Bearer planner-token"}
SUPPORT = {"Authorization": "Bearer support-token"}


def _seed_ai_scenario(client: TestClient) -> tuple[int, int, int, int]:
    sku = client.post(
        "/api/v1/skus",
        json={"sku_code": "SKU-AI", "name": "AI Widget"},
        headers={**PLANNER, "Idempotency-Key": "ai-sku"},
    ).json()
    loc1 = client.post(
        "/api/v1/locations",
        json={"code": "DEL", "name": "Delhi"},
        headers={**PLANNER, "Idempotency-Key": "ai-l1"},
    ).json()
    loc2 = client.post(
        "/api/v1/locations",
        json={"code": "BOM", "name": "Mumbai"},
        headers={**PLANNER, "Idempotency-Key": "ai-l2"},
    ).json()
    client.post(
        "/api/v1/inventory/adjust",
        json={
            "sku_id": sku["id"],
            "location_id": loc2["id"],
            "delta_qty": 4,
            "reason": "seed",
            "version": 0,
        },
        headers={**PLANNER, "Idempotency-Key": "ai-oh"},
    )
    # BOM has 4 on-hand + PO-23 arriving day 6 (total 9)
    client.post(
        "/api/v1/receipts",
        json={
            "receipt_code": "PO-23",
            "sku_id": sku["id"],
            "location_id": loc2["id"],
            "quantity": 5,
            "expected_arrival_time": (datetime.now() + timedelta(days=6)).isoformat(),
        },
        headers={**PLANNER, "Idempotency-Key": "ai-rec-nj"},
    )
    # DEL has PO-22 arriving day 3; if delayed by 5 days -> day 8 (worse than BOM day 6)
    rec = client.post(
        "/api/v1/receipts",
        json={
            "receipt_code": "PO-22",
            "sku_id": sku["id"],
            "location_id": loc1["id"],
            "quantity": 10,
            "expected_arrival_time": (datetime.now() + timedelta(days=3)).isoformat(),
        },
        headers={**PLANNER, "Idempotency-Key": "ai-rec"},
    ).json()
    ord_d = client.post(
        "/api/v1/orders",
        json={
            "order_number": "A104",
            "customer_name": "Acme",
            "priority": "HIGH",
            "preferred_location_id": loc1["id"],
            "lines": [{"sku_id": sku["id"], "requested_qty": 6}],
        },
        headers={**PLANNER, "Idempotency-Key": "ai-ord"},
    ).json()
    client.post(
        f"/api/v1/orders/{ord_d['id']}/confirm",
        json={"version": 1},
        headers={**PLANNER, "Idempotency-Key": "ai-conf"},
    )
    return int(sku["id"]), int(loc1["id"]), int(rec["id"]), int(ord_d["id"])


def test_planner_note_parse_preview_and_confirm(client: TestClient, db_session: Session) -> None:
    _, _, rec_id, ord_id = _seed_ai_scenario(client)
    rec_before = db_session.get(Receipt, rec_id)
    assert rec_before is not None
    orig_eta = rec_before.expected_arrival_time

    res = client.post(
        "/api/v1/ai/proposals",
        json={"note": "PO-22 slips by 5 days, move order A104 to BOM, customer wants partial"},
        headers={**PLANNER, "Idempotency-Key": "ai-p1"},
    )
    assert res.status_code == 201
    prop = res.json()
    assert len(prop["actions"]) == 3
    assert all(a["applicable"] for a in prop["actions"])
    assert len(prop["preview"]) >= 1

    # Preview changed nothing in DB
    db_session.expire_all()
    rec_after_prev = db_session.get(Receipt, rec_id)
    assert rec_after_prev is not None and rec_after_prev.expected_arrival_time == orig_eta

    # Confirm applies all 3 actions and audits
    conf = client.post(
        f"/api/v1/ai/proposals/{prop['id']}/confirm",
        json={"action_indices": prop["selected_indices"], "preview_hash": prop["preview_hash"]},
        headers={**PLANNER, "Idempotency-Key": "ai-c1"},
    )
    assert conf.status_code == 200
    assert conf.json()["status"] == "APPLIED"
    db_session.expire_all()
    ord_after = db_session.get(Order, ord_id)
    assert ord_after is not None and ord_after.status.value == "PARTIALLY_SHIPPED"
    audits = [a.reason or "" for a in db_session.scalars(select(AuditLog))]
    assert any(f"AI proposal #{prop['id']}:" in r for r in audits)

    # Confirming APPLIED proposal -> 409
    assert (
        client.post(
            f"/api/v1/ai/proposals/{prop['id']}/confirm",
            json={"action_indices": prop["selected_indices"], "preview_hash": prop["preview_hash"]},
            headers={**PLANNER, "Idempotency-Key": "ai-c1-again"},
        ).status_code
        == 409
    )


def test_preview_subset_sets_edited_decision(client: TestClient, db_session: Session) -> None:
    _seed_ai_scenario(client)
    prop = client.post(
        "/api/v1/ai/proposals",
        json={"note": "PO-22 slips by 5 days, move order A104 to BOM"},
        headers={**PLANNER, "Idempotency-Key": "ai-psub"},
    ).json()
    prev = client.post(
        f"/api/v1/ai/proposals/{prop['id']}/preview",
        json={"action_indices": [0]},
        headers={**PLANNER, "Idempotency-Key": "ai-psub-prev"},
    )
    assert prev.status_code == 200
    conf = client.post(
        f"/api/v1/ai/proposals/{prop['id']}/confirm",
        json={
            "action_indices": prev.json()["selected_indices"],
            "preview_hash": prev.json()["preview_hash"],
        },
        headers={**PLANNER, "Idempotency-Key": "ai-psub-conf"},
    )
    assert conf.status_code == 200
    inter = db_session.get(AiInteraction, prop["interaction_id"])
    assert inter is not None and inter.decision == AiDecision.EDITED


def test_proposal_stale_version_returns_409(client: TestClient) -> None:
    _, _, rec_id, _ = _seed_ai_scenario(client)
    prop = client.post(
        "/api/v1/ai/proposals",
        json={"note": "PO-22 slips by 2 days"},
        headers={**PLANNER, "Idempotency-Key": "ai-p2"},
    ).json()
    client.patch(
        f"/api/v1/receipts/{rec_id}",
        json={"quantity": 12, "reason": "Manual edit", "version": 1},
        headers=PLANNER,
    )
    conf = client.post(
        f"/api/v1/ai/proposals/{prop['id']}/confirm",
        json={"action_indices": prop["selected_indices"], "preview_hash": prop["preview_hash"]},
        headers={**PLANNER, "Idempotency-Key": "ai-c2"},
    )
    assert conf.status_code == 409


def test_proposal_changed_plan_returns_409(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    _seed_ai_scenario(client)
    # Set today to future so receipt is overdue, or advance today between preview & confirm
    base_today = now_utc()
    monkeypatch.setattr("app.services.planning.now_utc", lambda: base_today)
    prop = client.post(
        "/api/v1/ai/proposals",
        json={"note": "PO-22 slips by 2 days"},
        headers={**PLANNER, "Idempotency-Key": "ai-cp-1"},
    ).json()
    # Advance today past the receipt ETA so resulting plan date differs from preview
    monkeypatch.setattr("app.services.planning.now_utc", lambda: base_today + timedelta(days=10))
    conf = client.post(
        f"/api/v1/ai/proposals/{prop['id']}/confirm",
        json={"action_indices": prop["selected_indices"], "preview_hash": prop["preview_hash"]},
        headers={**PLANNER, "Idempotency-Key": "ai-cp-2"},
    )
    assert conf.status_code == 409


def test_one_failing_action_rolls_back_all(client: TestClient, db_session: Session) -> None:
    _, _, rec_id, _ = _seed_ai_scenario(client)
    rec_before = db_session.get(Receipt, rec_id)
    assert rec_before is not None
    orig_eta = rec_before.expected_arrival_time

    prop = client.post(
        "/api/v1/ai/proposals",
        json={"note": "PO-22 slips by 5 days, move order A104 to BOM"},
        headers={**PLANNER, "Idempotency-Key": "ai-rb-1"},
    ).json()

    # Force action 1 (REASSIGN_LOCATION) to fail during confirm while action 0 succeeds
    with (
        patch(
            "app.services.ai_preview.PlannerActionService.reassign_location",
            side_effect=RuntimeError("boom"),
        ),
        pytest.raises(RuntimeError),
    ):
        client.post(
            f"/api/v1/ai/proposals/{prop['id']}/confirm",
            json={"action_indices": prop["selected_indices"], "preview_hash": prop["preview_hash"]},
            headers={**PLANNER, "Idempotency-Key": "ai-rb-2"},
        )

    db_session.expire_all()
    rec_after = db_session.get(Receipt, rec_id)
    assert rec_after is not None and rec_after.expected_arrival_time == orig_eta


def test_unknown_code_flagged_and_reject(client: TestClient) -> None:
    _seed_ai_scenario(client)
    prop = client.post(
        "/api/v1/ai/proposals",
        json={"note": "PO-999 slips by 2 days"},
        headers={**PLANNER, "Idempotency-Key": "ai-p3"},
    ).json()
    assert prop["actions"][0]["applicable"] is False

    rej = client.post(
        f"/api/v1/ai/proposals/{prop['id']}/reject",
        headers={**PLANNER, "Idempotency-Key": "ai-r3"},
    )
    assert rej.status_code == 200
    assert rej.json()["status"] == "REJECTED"


def test_support_rbac_and_exception_summary(client: TestClient) -> None:
    _, _, _, ord_id = _seed_ai_scenario(client)
    assert (
        client.post(
            "/api/v1/ai/proposals",
            json={"note": "PO-22 slips by 2 days"},
            headers={**SUPPORT, "Idempotency-Key": "ai-sup"},
        ).status_code
        == 403
    )
    summary = client.post(
        f"/api/v1/ai/orders/{ord_id}/exception-summary",
        headers={**SUPPORT, "Idempotency-Key": "ai-sum-1"},
    )
    assert summary.status_code == 200
    assert "what_happened" in summary.json()


def test_summary_no_exceptions_returns_422(client: TestClient) -> None:
    sku = client.post(
        "/api/v1/skus",
        json={"sku_code": "S-OK", "name": "OK"},
        headers={**PLANNER, "Idempotency-Key": "sok"},
    ).json()
    loc = client.post(
        "/api/v1/locations",
        json={"code": "L-OK", "name": "OK"},
        headers={**PLANNER, "Idempotency-Key": "lok"},
    ).json()
    client.post(
        "/api/v1/inventory/adjust",
        json={
            "sku_id": sku["id"],
            "location_id": loc["id"],
            "delta_qty": 10,
            "reason": "ok",
            "version": 0,
        },
        headers={**PLANNER, "Idempotency-Key": "ohok"},
    )
    o = client.post(
        "/api/v1/orders",
        json={
            "order_number": "ORD-OK",
            "customer_name": "C",
            "priority": "LOW",
            "lines": [{"sku_id": sku["id"], "requested_qty": 2}],
        },
        headers={**PLANNER, "Idempotency-Key": "ook"},
    ).json()
    client.post(
        f"/api/v1/orders/{o['id']}/confirm",
        json={"version": 1},
        headers={**PLANNER, "Idempotency-Key": "cok"},
    )
    res = client.post(
        f"/api/v1/ai/orders/{o['id']}/exception-summary",
        headers={**SUPPORT, "Idempotency-Key": "sum-ok"},
    )
    assert res.status_code == 422


def test_provider_failure_503_and_invalid_json_502_logged(
    client: TestClient, db_session: Session
) -> None:
    with patch("app.services.ai_proposals.get_ai_provider") as mock_get:
        mock_get.return_value.complete.side_effect = ProviderTransientError("down")
        with patch("app.ai.resilience.time.sleep"):
            r503 = client.post(
                "/api/v1/ai/proposals",
                json={"note": "PO-22 slips by 2 days"},
                headers={**PLANNER, "Idempotency-Key": "ai-503"},
            )
        assert r503.status_code == 503

    with patch("app.services.ai_proposals.get_ai_provider") as mock_get:
        mock_get.return_value.complete.return_value = "not-json"
        r502 = client.post(
            "/api/v1/ai/proposals",
            json={"note": "PO-22 slips by 2 days"},
            headers={**PLANNER, "Idempotency-Key": "ai-502"},
        )
        assert r502.status_code == 502

    interactions = list(db_session.scalars(select(AiInteraction)))
    assert len(interactions) == 2
    assert all(i.error is not None for i in interactions)


def test_rate_limit_429_returns_retry_after(client: TestClient) -> None:
    tight = TokenBucketLimiter(rate_per_min=1)
    with patch("app.services.ai_proposals.ai_limiter", tight):
        r1 = client.post(
            "/api/v1/ai/proposals",
            json={"note": "PO-999 slips by 1 day"},
            headers={**PLANNER, "Idempotency-Key": "rl-1"},
        )
        assert r1.status_code == 201
        r2 = client.post(
            "/api/v1/ai/proposals",
            json={"note": "PO-999 slips by 1 day"},
            headers={**PLANNER, "Idempotency-Key": "rl-2"},
        )
        assert r2.status_code == 429
        assert "Retry-After" in r2.headers


def test_resilience_retries_breaker_and_rate_limit() -> None:
    breaker = CircuitBreaker(failure_threshold=2, reset_seconds=30.0)
    calls = 0

    def flaky() -> str:
        nonlocal calls
        calls += 1
        if calls < 2:
            raise ProviderTransientError("timeout")
        return "ok"

    assert call_with_retry(flaky, breaker, max_retries=2, sleep_fn=lambda _: None) == "ok"

    def always_fail() -> str:
        raise ProviderTransientError("500")

    for _ in range(2):
        with contextlib.suppress(ServiceUnavailableError):
            call_with_retry(always_fail, breaker, max_retries=0, sleep_fn=lambda _: None)
    assert not breaker.allow_request()

    limiter = TokenBucketLimiter(rate_per_min=1)
    limiter.consume("u1")
    with pytest.raises(RateLimitError) as exc_info:
        limiter.consume("u1")
    assert exc_info.value.status_code == 429


def test_exception_summary_schema_retry_and_fences(client: TestClient) -> None:
    _, _, _, ord_id = _seed_ai_scenario(client)
    valid_fenced = (
        '```json\n{"what_happened": "Shortage", "current_plan": "Backordered", '
        '"next_best_actions": ["Expedite"]}\n```'
    )
    with patch("app.services.ai_summary.get_ai_provider") as mock_get:
        mock_get.return_value.complete.side_effect = [
            '{"summary": "missing fields"}',
            valid_fenced,
        ]
        res = client.post(
            f"/api/v1/ai/orders/{ord_id}/exception-summary",
            headers={**PLANNER, "Idempotency-Key": "sum-retry-ok"},
        )
        assert res.status_code == 200
        assert res.json()["what_happened"] == "Shortage"
        assert mock_get.return_value.complete.call_count == 2


def test_exception_summary_invalid_types_returns_502_and_logs(
    client: TestClient, db_session: Session
) -> None:
    _, _, _, ord_id = _seed_ai_scenario(client)
    bad = '{"what_happened": 123, "current_plan": "ok", "next_best_actions": "not-a-list"}'
    with patch("app.services.ai_summary.get_ai_provider") as mock_get:
        mock_get.return_value.complete.side_effect = [bad, bad]
        res = client.post(
            f"/api/v1/ai/orders/{ord_id}/exception-summary",
            headers={**PLANNER, "Idempotency-Key": "sum-retry-fail"},
        )
        assert res.status_code == 502
        assert "invalid summary format" in res.json()["error"]["message"].lower()

    interactions = list(db_session.scalars(select(AiInteraction)))
    assert any(i.error is not None and "Invalid model output" in i.error for i in interactions)


def test_summary_context_enriched_and_id_free(client: TestClient) -> None:
    _, _, _, ord_id = _seed_ai_scenario(client)
    with patch("app.services.ai_summary.get_ai_provider") as mock_get:
        mock_get.return_value.complete.return_value = (
            '{"what_happened": "ok", "current_plan": "- SKU", "next_best_actions": ["Act"]}'
        )
        res = client.post(
            f"/api/v1/ai/orders/{ord_id}/exception-summary",
            headers={**PLANNER, "Idempotency-Key": "sum-ctx-1"},
        )
        assert res.status_code == 200
        sent_prompt = mock_get.return_value.complete.call_args[0][1]
        assert "line_id" not in sent_prompt
        assert "receipt_id" not in sent_prompt
        assert "sku_code" in sent_prompt
        assert "product_name" in sent_prompt
        assert "competing_demand" in sent_prompt


def test_two_client_confirm_mismatch_returns_409_without_mutation(
    client: TestClient, db_session: Session
) -> None:
    _, _, rec_id, _ = _seed_ai_scenario(client)
    with patch("app.services.ai_proposals.get_ai_provider") as mock_get:
        mock_get.return_value.complete.return_value = (
            '{"actions": ['
            '{"type": "DELAY_RECEIPT", "receipt_code": "R-AI-1", "days": 2, '
            '"confidence": 0.9, "explanation": "A"},'
            '{"type": "DELAY_RECEIPT", "receipt_code": "R-AI-1", "days": 4, '
            '"confidence": 0.9, "explanation": "B"}'
            "]}"
        )
        prop = client.post(
            "/api/v1/ai/proposals",
            json={"note": "Delay R-AI-1 by 2 or 4 days"},
            headers={**PLANNER, "Idempotency-Key": "2c-gen"},
        )
        assert prop.status_code == 201
        pid = prop.json()["id"]

    # Client A previews [0], Client B overwrites preview to [1]
    assert (
        client.post(
            f"/api/v1/ai/proposals/{pid}/preview",
            json={"action_indices": [0]},
            headers={**PLANNER, "Idempotency-Key": "2c-prev-a"},
        ).status_code
        == 200
    )
    assert (
        client.post(
            f"/api/v1/ai/proposals/{pid}/preview",
            json={"action_indices": [1]},
            headers={**PLANNER, "Idempotency-Key": "2c-prev-b"},
        ).status_code
        == 200
    )

    # Client A confirms its reviewed [0] -> rejected with 409, no mutation
    conf = client.post(
        f"/api/v1/ai/proposals/{pid}/confirm",
        json={"action_indices": [0], "preview_hash": prop.json()["preview_hash"]},
        headers={**PLANNER, "Idempotency-Key": "2c-conf-a"},
    )
    assert conf.status_code == 409
    rec = client.get(f"/api/v1/receipts/{rec_id}", headers=PLANNER).json()
    assert rec["version"] == 1

    # Identical action_indices with stale preview_hash -> 409
    conf_stale_hash = client.post(
        f"/api/v1/ai/proposals/{pid}/confirm",
        json={"action_indices": [1], "preview_hash": "0000000000000000"},
        headers={**PLANNER, "Idempotency-Key": "2c-conf-stale-hash"},
    )
    assert conf_stale_hash.status_code == 409


def test_ambiguous_or_incomplete_delay_requests_clarification(client: TestClient) -> None:
    _seed_ai_scenario(client)
    for idx, note in enumerate(
        [
            "Please delay the shipment",
            "Either R-101 or R-102 slips by 3 days, but I do not know which receipt.",
        ]
    ):
        res = client.post(
            "/api/v1/ai/proposals",
            json={"note": note},
            headers={**PLANNER, "Idempotency-Key": f"ambig-{idx}"},
        )
        assert res.status_code == 201
        body = res.json()
        assert len(body["actions"]) == 1
        assert body["actions"][0]["applicable"] is False
        assert "clarification" in body["actions"][0]["explanation"].lower()

        # Empty selection confirmation must return 422 and keep status PENDING
        conf = client.post(
            f"/api/v1/ai/proposals/{body['id']}/confirm",
            json={"action_indices": [], "preview_hash": body["preview_hash"]},
            headers={**PLANNER, "Idempotency-Key": f"ambig-conf-{idx}"},
        )
        assert conf.status_code == 422
        assert (
            client.get(f"/api/v1/ai/proposals/{body['id']}", headers=PLANNER).json()["status"]
            == "PENDING"
        )


def test_ai_customer_message_draft_and_save(client: TestClient) -> None:
    sku_resp = client.post(
        "/api/v1/skus",
        json={
            "sku_code": "MSG-SKU-1",
            "name": "Message Widget",
            "uom": "each",
            "lead_time_days": 5,
        },
        headers={"Authorization": "Bearer planner-token", "Idempotency-Key": "msg-sku-1"},
    )
    assert sku_resp.status_code == 201
    sku_id = sku_resp.json()["id"]

    ord_resp = client.post(
        "/api/v1/orders",
        json={
            "order_number": "ORD-MSG-1",
            "customer_name": "Acme Corp",
            "priority": "HIGH",
            "lines": [{"sku_id": sku_id, "requested_qty": 10}],
        },
        headers={"Authorization": "Bearer planner-token", "Idempotency-Key": "msg-ord-1"},
    )
    assert ord_resp.status_code == 201
    order_id = ord_resp.json()["id"]

    # Support can generate a customer message draft (non-destructive)
    draft_resp = client.post(
        f"/api/v1/ai/orders/{order_id}/customer-message",
        headers={"Authorization": "Bearer support-token"},
    )
    assert draft_resp.status_code == 200
    body = draft_resp.json()
    assert body["order_number"] == "ORD-MSG-1"
    assert body["customer_name"] == "Acme Corp"
    assert body["advisory_only"] is True
    assert "ORD-MSG-1" in body["message"]

    # Save approved message
    save_resp = client.post(
        f"/api/v1/orders/{order_id}/communications",
        json={"message": body["message"]},
        headers={"Authorization": "Bearer support-token"},
    )
    assert save_resp.status_code == 201
    saved = save_resp.json()
    assert saved["order_id"] == order_id
    assert saved["created_by"] == "support@controltower.local"

    # List saved communications
    list_resp = client.get(
        f"/api/v1/orders/{order_id}/communications",
        headers={"Authorization": "Bearer planner-token"},
    )
    assert list_resp.status_code == 200
    assert len(list_resp.json()) == 1
    assert list_resp.json()[0]["id"] == saved["id"]


def test_ai_shortage_insights(client: TestClient) -> None:
    sku_resp = client.post(
        "/api/v1/skus",
        json={
            "sku_code": "INS-SKU-1",
            "name": "Insight Widget",
            "uom": "each",
            "lead_time_days": 7,
        },
        headers={"Authorization": "Bearer planner-token", "Idempotency-Key": "ins-sku-1"},
    )
    assert sku_resp.status_code == 201
    sku_id = sku_resp.json()["id"]

    ord_resp = client.post(
        "/api/v1/orders",
        json={
            "order_number": "ORD-INS-1",
            "customer_name": "Globex",
            "priority": "HIGH",
            "lines": [{"sku_id": sku_id, "requested_qty": 12}],
        },
        headers={"Authorization": "Bearer planner-token", "Idempotency-Key": "ins-ord-1"},
    )
    assert ord_resp.status_code == 201
    order_id = ord_resp.json()["id"]
    client.post(
        f"/api/v1/orders/{order_id}/confirm",
        json={"version": 1},
        headers={"Authorization": "Bearer planner-token", "Idempotency-Key": "ins-conf-1"},
    )

    resp = client.post(
        f"/api/v1/ai/shortage-insights?sku_id={sku_id}",
        headers={"Authorization": "Bearer support-token"},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["advisory_only"] is True
    assert len(body["insights"]) == 1
    ins = body["insights"][0]
    assert ins["sku_code"] == "INS-SKU-1"
    assert ins["shortage_qty"] == 12
    assert ins["risk_level"] == "CRITICAL"
    assert "ORD-INS-1" in ins["affected_orders"]


def test_customer_message_o2001_split_and_stub_fallback(
    client: TestClient, monkeypatch: object
) -> None:
    sku_id = client.post(
        "/api/v1/skus",
        json={"sku_code": "CM-SKU-1", "name": "CM Widget", "uom": "each", "lead_time_days": 5},
        headers={"Authorization": "Bearer planner-token", "Idempotency-Key": "cm-sku-1"},
    ).json()["id"]
    loc_id = client.post(
        "/api/v1/locations",
        json={"code": "BOM-CM", "name": "BOM CM DC", "timezone": "UTC"},
        headers={"Authorization": "Bearer planner-token", "Idempotency-Key": "cm-loc-1"},
    ).json()["id"]
    client.post(
        "/api/v1/inventory/adjust",
        json={
            "sku_id": sku_id,
            "location_id": loc_id,
            "delta_qty": 4,
            "version": 0,
            "reason": "init",
        },
        headers={"Authorization": "Bearer planner-token", "Idempotency-Key": "cm-adj-1"},
    )
    client.post(
        "/api/v1/receipts",
        json={
            "receipt_code": "R-101",
            "sku_id": sku_id,
            "location_id": loc_id,
            "quantity": 2,
            "expected_arrival_time": "2026-12-20T12:00:00",
        },
        headers={"Authorization": "Bearer planner-token", "Idempotency-Key": "cm-rec-1"},
    )
    ord_id = client.post(
        "/api/v1/orders",
        json={
            "order_number": "O-2001",
            "customer_name": "Stark",
            "priority": "HIGH",
            "requested_ship_date": "2026-12-15",
            "lines": [{"sku_id": sku_id, "requested_qty": 6}],
        },
        headers={"Authorization": "Bearer planner-token", "Idempotency-Key": "cm-ord-1"},
    ).json()["id"]
    client.post(
        f"/api/v1/orders/{ord_id}/confirm",
        json={"version": 1},
        headers={"Authorization": "Bearer planner-token", "Idempotency-Key": "cm-conf-1"},
    )

    # 1. Mock provider
    r_mock = client.post(
        f"/api/v1/ai/orders/{ord_id}/customer-message",
        headers={"Authorization": "Bearer support-token"},
    )
    assert r_mock.status_code == 200
    msg = r_mock.json()["message"]
    assert "BOM-CM" in msg
    assert "R-101" in msg
    assert "4" in msg and "2" in msg
    assert "Risk:" in msg
    assert "Options:" in msg
    assert "Next update: 2026-12-20" in msg

    # 2. Stub provider returning generic text -> appends Details section
    class _StubProvider:
        name = "stub"
        model = "stub-1"

        def complete(self, _sys: str, _usr: str) -> str:
            return '{"message": "Your order is being processed."}'

    monkeypatch.setattr("app.services.ai_summary.get_ai_provider", lambda: _StubProvider())  # type: ignore[attr-defined]
    r_stub = client.post(
        f"/api/v1/ai/orders/{ord_id}/customer-message",
        headers={"Authorization": "Bearer support-token"},
    )
    assert r_stub.status_code == 200
    stub_msg = r_stub.json()["message"]
    assert "Details:" in stub_msg
    assert "BOM-CM" in stub_msg
    assert "R-101" in stub_msg


def test_customer_message_uses_recorded_shipment_for_partial_order(
    client: TestClient, db_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    sku = client.post(
        "/api/v1/skus",
        json={"sku_code": "SKU-1007", "name": "Noise-Cancel Headset"},
        headers={**PLANNER, "Idempotency-Key": "draft-partial-sku"},
    ).json()
    loc = client.post(
        "/api/v1/locations",
        json={"code": "BOM", "name": "Mumbai DC", "timezone": "Asia/Kolkata"},
        headers={**PLANNER, "Idempotency-Key": "draft-partial-location"},
    ).json()
    stock = client.post(
        "/api/v1/inventory/adjust",
        json={
            "sku_id": sku["id"],
            "location_id": loc["id"],
            "delta_qty": 1,
            "version": 0,
            "reason": "isolated test stock",
        },
        headers={**PLANNER, "Idempotency-Key": "draft-partial-stock"},
    )
    assert stock.status_code == 200
    order = client.post(
        "/api/v1/orders",
        json={
            "order_number": "O-4003",
            "customer_name": "Demo customer",
            "priority": "HIGH",
            "requested_ship_date": "2026-12-15",
            "lines": [{"sku_id": sku["id"], "requested_qty": 12}],
        },
        headers={**PLANNER, "Idempotency-Key": "draft-partial-order"},
    ).json()
    order_url = f"/api/v1/orders/{order['id']}"
    draft_url = f"/api/v1/ai/orders/{order['id']}/customer-message"
    confirmed = client.post(
        order_url + "/confirm",
        json={"version": order["version"]},
        headers={**PLANNER, "Idempotency-Key": "draft-partial-confirm"},
    ).json()
    before = client.post(draft_url, headers=SUPPORT)
    assert before.status_code == 200
    assert "ordered 12, shipped 0, outstanding 12" in before.json()["message"]
    assert "Remaining allocated supply (not shipped): 1 on-hand at BOM" in before.json()["message"]
    assert "Shipped 1 unit from" not in before.json()["message"]

    released = client.post(
        order_url + "/release",
        json={"version": confirmed["version"]},
        headers={**PLANNER, "Idempotency-Key": "draft-partial-release"},
    ).json()
    monkeypatch.setattr(
        "app.services.order_shipping.now_utc", lambda: datetime(2026, 12, 12, 20, 1)
    )
    shipped = client.post(
        order_url + "/ship",
        json={
            "version": released["version"],
            "lines": [{"line_id": confirmed["lines"][0]["id"], "qty": 1}],
        },
        headers={**PLANNER, "Idempotency-Key": "draft-partial-ship"},
    )
    assert shipped.status_code == 200
    assert shipped.json()["status"] == "PARTIALLY_SHIPPED"

    seen: dict[str, object] = {}

    class _UntrustedProvider:
        name = "stub-live"
        model = "stub-shipment"

        def complete(self, prompt: str, context: str) -> str:
            seen.update(json.loads(context))
            assert "only by shipments" in prompt
            return '{"tone":"apologetic","message":"12 units shipped in full on 2026-12-18."}'

    for provider in ("mock", "live-stub"):
        if provider == "live-stub":
            monkeypatch.setattr(
                "app.services.ai_summary.get_ai_provider", lambda: _UntrustedProvider()
            )
        after = client.post(draft_url, headers=SUPPORT)
        assert after.status_code == 200
        answer = after.json()
        assert answer["advisory_only"] is True
        message = answer["message"]
        assert "ordered 12, shipped 1, outstanding 11" in message
        assert "allocated 0, backordered 11" in message
        assert "Shipped 1 unit from BOM (Mumbai DC) on 2026-12-13." in message
        assert "Noise-Cancel Headset (SKU-1007)" in message
        assert "No confirmed ship date for the outstanding units yet." in message
        assert "Risk:" in message and "Options:" in message and "Next update:" in message
        assert "2026-12-18" not in message and "shipped in full" not in message
    assert seen["order_status"] == "PARTIALLY_SHIPPED"
    assert seen["totals"] == {
        "ordered": 12,
        "shipped": 1,
        "outstanding": 11,
        "allocated": 0,
        "backordered": 11,
        "canceled": 0,
    }
    audit = db_session.scalar(select(AiInteraction).where(AiInteraction.provider == "stub-live"))
    assert audit is not None and audit.prompt_version == "customer_message_v2"


def test_shortage_insights_scoped_exceptions_and_fulfilling(client: TestClient) -> None:
    s1 = client.post(
        "/api/v1/skus",
        json={"sku_code": "SC-SKU-1", "name": "Scoped 1", "uom": "each", "lead_time_days": 5},
        headers={"Authorization": "Bearer planner-token", "Idempotency-Key": "sc-sku-1"},
    ).json()["id"]
    s2 = client.post(
        "/api/v1/skus",
        json={"sku_code": "SC-SKU-2", "name": "Scoped 2", "uom": "each", "lead_time_days": 5},
        headers={"Authorization": "Bearer planner-token", "Idempotency-Key": "sc-sku-2"},
    ).json()["id"]
    loc_id = client.post(
        "/api/v1/locations",
        json={"code": "BOM-SC", "name": "BOM SC", "timezone": "UTC"},
        headers={"Authorization": "Bearer planner-token", "Idempotency-Key": "sc-loc-1"},
    ).json()["id"]
    client.post(
        "/api/v1/inventory/adjust",
        json={"sku_id": s1, "location_id": loc_id, "delta_qty": 5, "version": 0, "reason": "init"},
        headers={"Authorization": "Bearer planner-token", "Idempotency-Key": "sc-adj-1"},
    )
    ord_id = client.post(
        "/api/v1/orders",
        json={
            "order_number": "ORD-SC-1",
            "customer_name": "Wayne",
            "priority": "HIGH",
            "lines": [
                {"sku_id": s1, "requested_qty": 5},
                {"sku_id": s2, "requested_qty": 4},
            ],
        },
        headers={"Authorization": "Bearer planner-token", "Idempotency-Key": "sc-ord-1"},
    ).json()["id"]
    client.post(
        f"/api/v1/orders/{ord_id}/confirm",
        json={"version": 1},
        headers={"Authorization": "Bearer planner-token", "Idempotency-Key": "sc-conf-1"},
    )
    client.post(
        f"/api/v1/orders/{ord_id}/release",
        json={"version": 2},
        headers={"Authorization": "Bearer planner-token", "Idempotency-Key": "sc-rel-1"},
    )

    resp = client.post(
        "/api/v1/ai/shortage-insights",
        headers={"Authorization": "Bearer support-token"},
    )
    assert resp.status_code == 200
    items = {i["sku_code"]: i for i in resp.json()["insights"]}
    assert "SC-SKU-1" not in items
    assert "SC-SKU-2" in items
    assert items["SC-SKU-2"]["shortage_qty"] == 4
    assert "BACKORDER" in items["SC-SKU-2"]["causes"]


def test_shortage_insights_logs_audit_row_on_provider_failure(
    client: TestClient, monkeypatch: object
) -> None:
    s1 = client.post(
        "/api/v1/skus",
        json={"sku_code": "FAIL-SKU-1", "name": "Fail Widget", "uom": "each", "lead_time_days": 5},
        headers={"Authorization": "Bearer planner-token", "Idempotency-Key": "fl-sku-1"},
    ).json()["id"]
    ord_id = client.post(
        "/api/v1/orders",
        json={
            "order_number": "ORD-FL-1",
            "customer_name": "Oscorp",
            "priority": "MED",
            "lines": [{"sku_id": s1, "requested_qty": 3}],
        },
        headers={"Authorization": "Bearer planner-token", "Idempotency-Key": "fl-ord-1"},
    ).json()["id"]
    client.post(
        f"/api/v1/orders/{ord_id}/confirm",
        json={"version": 1},
        headers={"Authorization": "Bearer planner-token", "Idempotency-Key": "fl-conf-1"},
    )

    class _FailingProvider:
        name = "failing"
        model = "fail-1"

        def complete(self, _sys: str, _usr: str) -> str:
            raise RuntimeError("provider down")

    monkeypatch.setattr("app.services.ai_summary.get_ai_provider", lambda: _FailingProvider())  # type: ignore[attr-defined]
    resp = client.post(
        f"/api/v1/ai/shortage-insights?sku_id={s1}",
        headers={"Authorization": "Bearer support-token"},
    )
    assert resp.status_code == 200
    assert len(resp.json()["insights"]) == 1
    interactions = client.get(
        "/api/v1/ai/interactions",
        headers={"Authorization": "Bearer planner-token"},
    ).json()
    assert any(i["prompt_version"] == "shortage_insights_v1" and i["error"] for i in interactions)
