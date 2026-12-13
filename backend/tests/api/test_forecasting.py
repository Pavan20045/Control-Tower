from datetime import datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.catalog import Location, Sku
from app.models.orders import Order, OrderLine, OrderStatus, Priority
from app.services import forecasting

PATH = "/api/v1/forecasting/demand"
PLANNER = {"Authorization": "Bearer planner-token"}
SUPPORT = {"Authorization": "Bearer support-token"}
T0 = datetime(2026, 6, 10, 18, 31)


def _catalog(db: Session) -> tuple[Sku, Sku, Location, Location]:
    sku, spare = (
        Sku(sku_code="S1", name="First", unit_of_measure="each"),
        Sku(sku_code="S2", name="Spare"),
    )
    main, other = Location(code="M1", name="Mumbai"), Location(code="D1", name="Delhi")
    db.add_all([sku, spare, main, other])
    db.flush()
    return sku, spare, main, other


def _line(
    db: Session,
    number: str,
    sku: Sku,
    recorded: datetime,
    *,
    order_site: Location | None = None,
    line_site: Location | None = None,
    status: OrderStatus = OrderStatus.CONFIRMED,
    requested: int = 12,
    shipped: int = 0,
    added_at: datetime | None = None,
    canceled_line: bool = False,
) -> None:
    order = Order(
        order_number=number,
        customer_name="Test demand fixture",
        priority=Priority.MED,
        status=status,
        confirmed_at=None if status == OrderStatus.DRAFT else recorded,
        preferred_location_id=order_site.id if order_site else None,
        canceled_at=recorded + timedelta(days=1) if status == OrderStatus.CANCELED else None,
        created_at=recorded - timedelta(hours=12),
    )
    db.add(order)
    db.flush()
    db.add(
        OrderLine(
            order_id=order.id,
            sku_id=sku.id,
            requested_qty=requested,
            shipped_qty=shipped,
            preferred_location_id=line_site.id if line_site else None,
            created_at=added_at or order.created_at,
            canceled_at=recorded + timedelta(hours=1) if canceled_line else None,
        )
    )


def test_read_scope_and_order_lifecycle(
    client: TestClient, db_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(forecasting, "now_utc", lambda: T0)
    sku, spare, main, other = _catalog(db_session)
    recorded = datetime(2026, 6, 1, 16, 0)
    _line(
        db_session,
        "P",
        sku,
        recorded,
        order_site=main,
        status=OrderStatus.PARTIALLY_SHIPPED,
        shipped=4,
    )
    _line(db_session, "C1", sku, recorded, order_site=main, status=OrderStatus.CANCELED, shipped=3)
    _line(db_session, "C2", sku, recorded, order_site=main, status=OrderStatus.CANCELED)
    _line(db_session, "C3", sku, recorded, order_site=main, canceled_line=True)
    _line(db_session, "D", sku, recorded, order_site=main, status=OrderStatus.DRAFT)
    _line(db_session, "X", spare, recorded, order_site=main)
    _line(db_session, "U", sku, recorded)
    _line(db_session, "A", sku, recorded, order_site=main, line_site=other)
    _line(
        db_session,
        "B",
        sku,
        recorded,
        order_site=other,
        line_site=main,
        added_at=recorded + timedelta(hours=4),
    )
    _line(db_session, "TODAY", sku, datetime(2026, 6, 10, 18, 30), order_site=main)
    db_session.commit()
    params = {"sku_id": sku.id, "location_id": main.id, "horizon_days": 7}
    response = client.get(PATH, params=params, headers=PLANNER)
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "insufficient_data"
    assert data["history_provenance"] == "operational"
    assert data["as_of"] == "2026-06-10" and data["timezone"] == "Asia/Kolkata"
    assert data["history"][:2] == [
        {"date": "2026-06-01", "quantity": 15},
        {"date": "2026-06-02", "quantity": 12},
    ]
    assert data["history"][-1] == {"date": "2026-06-10", "quantity": 0}
    assert sum(point["quantity"] for point in data["history"]) == 27
    assert data["average_daily_demand"] == 2.7
    assert data["forecast"] == [] and data["forecast_total"] is None
    assert data["reliability"]["mae"] is None
    assert "no-store" in response.headers["Cache-Control"]
    assert db_session.scalar(select(func.count(Order.id))) == 10


@pytest.mark.parametrize(
    ("prefix", "provenance"), [("S", "operational"), ("HIST-DEMO-", "synthetic_demo")]
)
def test_generated_forecasts_are_advisory_and_role_guarded(
    client: TestClient,
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
    prefix: str,
    provenance: str,
) -> None:
    monkeypatch.setattr(forecasting, "now_utc", lambda: T0)
    monkeypatch.setattr(settings, "demo_supervisor_token", SecretStr("forecast-super-fixture"))
    supervisor = {"Authorization": "Bearer forecast-super-fixture"}
    sku, _, main, _ = _catalog(db_session)
    for day in range(100, 0, -1):
        _line(db_session, f"{prefix}{day}", sku, T0 - timedelta(days=day), order_site=main)
    db_session.commit()
    params = {"sku_id": sku.id, "location_id": main.id, "horizon_days": 7}
    assert client.get(PATH, params=params).status_code == 401
    assert client.get(PATH, params=params, headers=SUPPORT).status_code == 403
    for headers in [PLANNER, supervisor]:
        resp = client.get(PATH, params=params, headers=headers)
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "ready"
        assert data["history_provenance"] == provenance
        assert data["forecast"][0] == {"date": "2026-06-11", "quantity": 12}
        assert data["forecast_total"] == 84
        assert data["average_daily_demand"] == 12
        assert data["trend"] == "stable" and data["uom"] == "each"
        assert data["reliability"]["mae"] == 0
        assert data["reliability"]["validation_points"] == 14
        if provenance == "synthetic_demo":
            assert "not a measure of real-world forecast accuracy" in data["reliability"]["message"]
        else:
            assert "synthetic demo" not in data["reliability"]["message"]
    assert (
        client.get(PATH, params={**params, "horizon_days": 15}, headers=PLANNER).status_code == 422
    )
    assert (
        client.get(PATH, params={**params, "sku_id": sku.id + 99}, headers=PLANNER).status_code
        == 404
    )
    assert (
        client.get(
            PATH, params={**params, "location_id": main.id + 99}, headers=PLANNER
        ).status_code
        == 404
    )


@pytest.mark.parametrize(
    ("eligible_order_numbers", "provenance"),
    [
        ((), "none"),
        (("hist-demo-lowercase",), "operational"),
        (("HIST-DEMO-qualifying",), "synthetic_demo"),
        (("ORD-qualifying", "HIST-DEMO-qualifying"), "mixed"),
    ],
)
def test_provenance_counts_only_positive_booked_demand_in_scope(
    client: TestClient,
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
    eligible_order_numbers: tuple[str, ...],
    provenance: str,
) -> None:
    monkeypatch.setattr(forecasting, "now_utc", lambda: T0)
    sku, spare, main, other = _catalog(db_session)
    booked = T0 - timedelta(days=20)
    _line(db_session, "HIST-DEMO-other-item", spare, booked, order_site=main)
    _line(db_session, "HIST-DEMO-other-site", sku, booked, order_site=other)
    _line(db_session, "HIST-DEMO-current-day", sku, T0, order_site=main)
    _line(
        db_session, "HIST-DEMO-older-than-lookback", sku, T0 - timedelta(days=366), order_site=main
    )
    _line(db_session, "HIST-DEMO-draft", sku, booked, order_site=main, status=OrderStatus.DRAFT)
    _line(
        db_session, "HIST-DEMO-canceled", sku, booked, order_site=main, status=OrderStatus.CANCELED
    )
    for number in eligible_order_numbers:
        _line(db_session, number, sku, booked, order_site=main, requested=5)
    db_session.commit()

    result = client.get(
        PATH, params={"sku_id": sku.id, "location_id": main.id, "horizon_days": 7}, headers=PLANNER
    )
    assert result.status_code == 200
    data = result.json()
    assert data["history_provenance"] == provenance
    assert sum(point["quantity"] for point in data["history"]) == 5 * len(eligible_order_numbers)
