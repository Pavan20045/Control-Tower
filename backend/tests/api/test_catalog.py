from fastapi.testclient import TestClient

PLANNER_HEADERS = {"Authorization": "Bearer planner-token"}
SUPPORT_HEADERS = {"Authorization": "Bearer support-token"}


def test_sku_crud_idempotency_and_versioning(client: TestClient) -> None:
    # Missing Idempotency-Key -> 400
    res = client.post(
        "/api/v1/skus",
        json={"sku_code": "SKU-001", "name": "Widget A", "lead_time_days": 2},
        headers=PLANNER_HEADERS,
    )
    assert res.status_code == 400

    # Create SKU -> 201
    headers = {**PLANNER_HEADERS, "Idempotency-Key": "sku-create-1"}
    res = client.post(
        "/api/v1/skus",
        json={"sku_code": "SKU-001", "name": "Widget A", "lead_time_days": 2},
        headers=headers,
    )
    assert res.status_code == 201
    sku = res.json()
    assert sku["sku_code"] == "SKU-001"
    assert sku["version"] == 1

    # Replay same Idempotency-Key + same body -> 201 with same response
    replay = client.post(
        "/api/v1/skus",
        json={"sku_code": "SKU-001", "name": "Widget A", "lead_time_days": 2},
        headers=headers,
    )
    assert replay.status_code == 201
    assert replay.json() == sku

    # Reuse same Idempotency-Key + different body -> 422
    mismatch = client.post(
        "/api/v1/skus",
        json={"sku_code": "SKU-002", "name": "Widget B"},
        headers=headers,
    )
    assert mismatch.status_code == 422

    # Duplicate sku_code -> 409
    dup = client.post(
        "/api/v1/skus",
        json={"sku_code": "SKU-001", "name": "Duplicate"},
        headers={**PLANNER_HEADERS, "Idempotency-Key": "sku-create-2"},
    )
    assert dup.status_code == 409

    # Update SKU -> 200, version increments
    upd = client.patch(
        f"/api/v1/skus/{sku['id']}",
        json={"name": "Widget A+", "version": 1},
        headers=PLANNER_HEADERS,
    )
    assert upd.status_code == 200
    assert upd.json()["version"] == 2
    assert upd.json()["name"] == "Widget A+"

    # Stale version -> 409
    stale = client.patch(
        f"/api/v1/skus/{sku['id']}",
        json={"name": "Stale", "version": 1},
        headers=PLANNER_HEADERS,
    )
    assert stale.status_code == 409


def test_location_crud_and_role_permissions(client: TestClient) -> None:
    # Support role cannot create -> 403
    res = client.post(
        "/api/v1/locations",
        json={"code": "NJ-WH", "name": "New Jersey", "timezone": "America/New_York"},
        headers={**SUPPORT_HEADERS, "Idempotency-Key": "loc-1"},
    )
    assert res.status_code == 403

    # Planner creates -> 201
    res = client.post(
        "/api/v1/locations",
        json={"code": "NJ-WH", "name": "New Jersey", "timezone": "America/New_York"},
        headers={**PLANNER_HEADERS, "Idempotency-Key": "loc-1"},
    )
    assert res.status_code == 201
    loc = res.json()
    assert loc["code"] == "NJ-WH"

    # Support can read -> 200
    lst = client.get("/api/v1/locations", headers=SUPPORT_HEADERS)
    assert lst.status_code == 200
    assert len(lst.json()) == 1
