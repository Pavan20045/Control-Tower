from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.audit import AuditLog
from app.models.orders import Order, OrderCommunication, Priority


def test_retry_reuses_order_communication_and_audit(
    client: TestClient, db_session: Session
) -> None:
    order = Order(order_number="O-COMM-SAVE", customer_name="Demo customer", priority=Priority.MED)
    db_session.add(order)
    db_session.commit()
    url = f"/api/v1/orders/{order.id}/communications"
    headers = {
        "Authorization": "Bearer planner-token",
        "Idempotency-Key": "communication-retry-test",
    }

    message = {"message": "A partial shipment is ready for review."}
    first = client.post(url, headers=headers, json=message)
    duplicate = client.post(url, headers=headers, json=message)
    conflict = client.post(url, headers=headers, json={"message": "A different update."})

    assert first.status_code == duplicate.status_code == 201
    assert first.json() == duplicate.json()
    assert conflict.status_code == 422
    assert db_session.scalar(select(func.count()).select_from(OrderCommunication)) == 1
    assert (
        db_session.scalar(
            select(func.count())
            .select_from(AuditLog)
            .where(AuditLog.action == "ORDER_COMMUNICATION_SAVE")
        )
        == 1
    )
    assert client.get(url, headers=headers).json() == [first.json()]
