from datetime import date, timedelta

from fastapi.testclient import TestClient

from app.core.clock import today_business

PLANNER = {"Authorization": "Bearer planner-token"}
SUPPORT = {"Authorization": "Bearer support-token"}


def _seed_search_data(client: TestClient) -> None:
    sku = client.post(
        "/api/v1/skus",
        json={"sku_code": "SRCH-SKU", "name": "Search SKU"},
        headers={**PLANNER, "Idempotency-Key": "srch-sku"},
    ).json()
    loc = client.post(
        "/api/v1/locations",
        json={"code": "SRCH-LOC", "name": "Search Loc"},
        headers={**PLANNER, "Idempotency-Key": "srch-loc"},
    ).json()
    client.post(
        "/api/v1/inventory/adjust",
        json={
            "sku_id": sku["id"],
            "location_id": loc["id"],
            "delta_qty": 5,
            "reason": "seed",
            "version": 0,
        },
        headers={**PLANNER, "Idempotency-Key": "srch-oh"},
    )
    today = today_business()
    orders = [
        ("ORD-100", "Alpha Corp", "HIGH", today + timedelta(days=1), True),
        ("ORD-200", "Beta_Inc", "MED", today + timedelta(days=5), True),
        ("ORD-300", "Gamma%LLC", "LOW", None, False),
    ]
    for num, cust, prio, req, confirm in orders:
        o = client.post(
            "/api/v1/orders",
            json={
                "order_number": num,
                "customer_name": cust,
                "priority": prio,
                "requested_ship_date": req.isoformat() if req else None,
                "lines": [{"sku_id": sku["id"], "requested_qty": 5}],
            },
            headers={**PLANNER, "Idempotency-Key": f"srch-o-{num}"},
        ).json()
        if confirm:
            client.post(
                f"/api/v1/orders/{o['id']}/confirm",
                json={"version": 1},
                headers={**PLANNER, "Idempotency-Key": f"srch-c-{num}"},
            )


def test_search_by_order_number_and_customer_escapes_wildcards(client: TestClient) -> None:
    _seed_search_data(client)
    assert client.get("/api/v1/orders?q=ord-100", headers=SUPPORT).json()["total"] == 1
    assert client.get("/api/v1/orders?q=alpha", headers=SUPPORT).json()["total"] == 1
    assert client.get("/api/v1/orders?q=%25", headers=SUPPORT).json()["total"] == 1
    assert client.get("/api/v1/orders?q=_", headers=SUPPORT).json()["total"] == 1


def test_filters_single_and_combined(client: TestClient) -> None:
    _seed_search_data(client)
    assert client.get("/api/v1/orders?status=DRAFT", headers=SUPPORT).json()["total"] == 1
    assert client.get("/api/v1/orders?priority=HIGH", headers=SUPPORT).json()["total"] == 1
    assert (
        client.get("/api/v1/orders?exception_type=BACKORDER", headers=SUPPORT).json()["total"] == 1
    )
    assert (
        client.get("/api/v1/orders?status=CONFIRMED&priority=MED", headers=SUPPORT).json()["total"]
        == 1
    )


def test_date_fields_filtering(client: TestClient) -> None:
    _seed_search_data(client)
    today = today_business()
    assert (
        client.get(
            f"/api/v1/orders?date_field=created&date_from={today}&date_to={today}",
            headers=SUPPORT,
        ).json()["total"]
        == 3
    )
    req_to = today + timedelta(days=2)
    assert (
        client.get(
            f"/api/v1/orders?date_field=requested&date_from={today}&date_to={req_to}",
            headers=SUPPORT,
        ).json()["total"]
        == 1
    )
    assert (
        client.get(
            f"/api/v1/orders?date_field=promised&date_from={today}&date_to={today}",
            headers=SUPPORT,
        ).json()["total"]
        == 1
    )


def test_sorting_including_nulls_last(client: TestClient) -> None:
    _seed_search_data(client)
    by_old = client.get("/api/v1/orders?sort=oldest", headers=SUPPORT).json()["items"]
    assert [i["order_number"] for i in by_old] == ["ORD-100", "ORD-200", "ORD-300"]

    by_new = client.get("/api/v1/orders?sort=newest", headers=SUPPORT).json()["items"]
    assert [i["order_number"] for i in by_new] == ["ORD-300", "ORD-200", "ORD-100"]

    by_prom = client.get("/api/v1/orders?sort=promised_date", headers=SUPPORT).json()["items"]
    assert by_prom[0]["order_number"] == "ORD-100"
    assert by_prom[-1]["promised_date"] is None

    by_risk = client.get("/api/v1/orders?sort=risk", headers=SUPPORT).json()["items"]
    assert by_risk[0]["order_number"] == "ORD-200"


def test_pagination_and_invalid_params_return_422(client: TestClient) -> None:
    _seed_search_data(client)
    p1 = client.get("/api/v1/orders?page=1&page_size=2", headers=SUPPORT).json()
    assert len(p1["items"]) == 2
    assert p1["total"] == 3

    assert (
        client.get(
            f"/api/v1/orders?date_from={date(2026, 12, 10)}&date_to={date(2026, 12, 1)}",
            headers=SUPPORT,
        ).status_code
        == 422
    )
    assert client.get("/api/v1/orders?sort=invalid", headers=SUPPORT).status_code == 422
    assert client.get("/api/v1/orders?page=0", headers=SUPPORT).status_code == 422
