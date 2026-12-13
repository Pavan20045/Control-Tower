import json
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from httpx import Response

PLANNER = {"Authorization": "Bearer planner-token"}


def _post(client: TestClient, path: str, body: dict[str, object], key: str) -> Response:
    response: Response = client.post(
        f"/api/v1/{path}", json=body, headers={**PLANNER, "Idempotency-Key": key}
    )
    return response


def _create_order(client: TestClient, *, line_count: int) -> None:
    sku = _post(client, "skus", {"sku_code": "SKU-SEL", "name": "Widget"}, "selection-sku")
    assert sku.status_code == 201
    loc = _post(client, "locations", {"code": "BOM", "name": "Mumbai"}, "selection-location")
    assert loc.status_code == 201
    order = _post(
        client,
        "orders",
        {
            "order_number": "O-SELECT",
            "customer_name": "Fictional customer",
            "priority": "MED",
            "lines": [{"sku_id": sku.json()["id"], "requested_qty": 1}] * line_count,
        },
        "selection-order",
    )
    assert order.status_code == 201
    confirmed = _post(
        client, f"orders/{order.json()['id']}/confirm", {"version": 1}, "selection-confirm"
    )
    assert confirmed.status_code == 200


@pytest.mark.parametrize("indices", [[0, 0], [1], [-1]])
def test_invalid_selection_keeps_reviewed_preview(client: TestClient, indices: list[int]) -> None:
    _create_order(client, line_count=1)
    response = _post(
        client, "ai/proposals", {"note": "move order O-SELECT to BOM"}, "selection-proposal"
    )
    assert response.status_code == 201
    original = response.json()
    assert original["selected_indices"] == [0]
    proposal_path = f"ai/proposals/{original['id']}"
    assert (
        _post(
            client, f"{proposal_path}/preview", {"action_indices": indices}, "selection-preview"
        ).status_code
        == 422
    )
    assert (
        _post(
            client,
            f"{proposal_path}/confirm",
            {"action_indices": indices, "preview_hash": original["preview_hash"]},
            "selection-apply",
        ).status_code
        == 422
    )
    saved = client.get(f"/api/v1/{proposal_path}", headers=PLANNER).json()
    assert saved["status"] == "PENDING"
    assert saved["selected_indices"] == original["selected_indices"]
    assert saved["preview_hash"] == original["preview_hash"]


def test_explicit_sku_does_not_select_one_of_two_matching_lines(client: TestClient) -> None:
    _create_order(client, line_count=2)
    output = {
        "actions": [
            {
                "type": "REASSIGN_LOCATION",
                "order_number": "O-SELECT",
                "sku_code": "SKU-SEL",
                "location_code": "BOM",
                "confidence": 0.9,
                "explanation": "Move the requested product to Mumbai.",
            }
        ]
    }
    with patch("app.services.ai_proposals.get_ai_provider") as provider:
        provider.return_value.complete.return_value = json.dumps(output)
        response = _post(
            client,
            "ai/proposals",
            {"note": "Move SKU-SEL on O-SELECT to BOM"},
            "duplicate-sku-lines",
        )
    assert response.status_code == 201
    proposal = response.json()
    assert proposal["selected_indices"] == []
    assert proposal["preview"] == []
    assert proposal["actions"][0]["applicable"] is False
    assert proposal["actions"][0]["reason_unapplicable"] == "Ambiguous or unknown order line"
