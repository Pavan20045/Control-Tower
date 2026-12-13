from datetime import date, datetime

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models.orders import Order, OrderStatus, Priority

HEADERS = {"Authorization": "Bearer planner-token"}


def test_order_created_filter_matches_the_ist_calendar_day(
    client: TestClient, db_session: Session
) -> None:
    for label, stamp in (
        ("PREVIOUS", datetime(2026, 7, 1, 18, 29, 59)),
        ("START", datetime(2026, 7, 1, 18, 30)),
        ("END", datetime(2026, 7, 2, 18, 29, 59)),
        ("NEXT", datetime(2026, 7, 2, 18, 30)),
    ):
        db_session.add(
            Order(
                order_number=label,
                customer_name="Timezone fixture",
                priority=Priority.MED,
                status=OrderStatus.DRAFT,
                created_at=stamp,
                requested_ship_date=date(2026, 7, 3),
            )
        )
    db_session.commit()
    result = client.get(
        "/api/v1/orders",
        params={"date_field": "created", "date_from": "2026-07-02", "date_to": "2026-07-02"},
        headers=HEADERS,
    )
    assert result.status_code == 200
    assert {row["order_number"] for row in result.json()["items"]} == {"START", "END"}
    assert result.json()["total"] == 2

    requested = client.get(
        "/api/v1/orders",
        params={"date_field": "requested", "date_from": "2026-07-03", "date_to": "2026-07-03"},
        headers=HEADERS,
    )
    assert requested.status_code == 200
    assert requested.json()["total"] == 4
