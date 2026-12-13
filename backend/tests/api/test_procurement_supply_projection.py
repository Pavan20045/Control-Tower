from datetime import date, timedelta

from fastapi.testclient import TestClient
from sqlalchemy import update
from sqlalchemy.orm import Session
from test_supervisor_dashboard import _post, _sku
from test_supervisor_dashboard import supervisor_client as supervisor_client

from app.core.clock import business_date, now_utc
from app.models.supply import ReceiptEvent

_REPORT = "/api/v1/supervisor/reports"


def test_partial_credit_is_physical_or_future_but_never_both(
    supervisor_client: TestClient, db_session: Session
) -> None:
    client = supervisor_client
    site = _post(client, "/locations", {"code": "BOM", "name": "Test BOM"}, "part-site")
    sku = _sku(client, "PART-SKU", "each")
    clock = now_utc()
    receipt = _post(
        client,
        "/receipts",
        {
            "receipt_code": "PART-10",
            "sku_id": sku,
            "location_id": site["id"],
            "quantity": 10,
            "expected_arrival_time": (clock + timedelta(days=2)).isoformat(),
        },
        "part-receipt",
    )
    first = _post(
        client,
        f"/receipts/{receipt['id']}/receive",
        {"version": receipt["version"], "quantity": 4},
        "part-first",
    )
    timeline = client.get(
        f"/api/v1/skus/{sku}/timeline", headers={"Authorization": "Bearer planner-token"}
    ).json()
    assert [row["qty"] for row in timeline if row["kind"] == "ON_HAND"] == [4]
    assert [row["qty"] for row in timeline if row["kind"] == "RECEIPT"] == [6]

    db_session.execute(
        update(ReceiptEvent)
        .where(ReceiptEvent.receipt_id == receipt["id"])
        .values(created_at=clock - timedelta(days=1))
    )
    db_session.commit()
    _post(
        client, f"/receipts/{receipt['id']}/receive", {"version": first["version"]}, "part-second"
    )

    _assert_report_credits(client, business_date(clock - timedelta(days=1)), 4)
    _assert_report_credits(client, business_date(clock), 6)


def _assert_report_credits(client: TestClient, day: date, credited: int) -> None:
    result = client.post(
        _REPORT,
        json={"period": "custom", "date_from": str(day), "date_to": str(day)},
        headers={"Idempotency-Key": f"report-{day}"},
    )
    assert result.status_code == 200, result.text
    assert result.json()["inbound"]["received_by_uom"] == [{"uom": "each", "qty": credited}]
