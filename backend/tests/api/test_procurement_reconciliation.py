from dataclasses import replace

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.auth import Role, User
from app.core.clock import now_utc
from app.core.errors import ConflictError
from app.models.audit import AuditLog
from app.models.catalog import Location, Sku, SkuLock
from app.models.procurement import PurchaseOrder, PurchaseOrderLine, PurchaseOrderStatus, Supplier
from app.models.supply import (
    InventoryBalance,
    InventoryTransaction,
    InventoryTxType,
    Receipt,
    ReceiptEvent,
    ReceiptStatus,
)
from app.services.procurement_reconciliation import apply_reconciliation, plan_reconciliation

_ACTOR = User("system:test-po-repair", Role.SUPERVISOR)


def _post_fixture_receipt(db: Session, receipt: Receipt) -> InventoryTransaction:
    movement = InventoryTransaction(
        sku_id=receipt.sku_id,
        location_id=receipt.location_id,
        delta_qty=2,
        balance_after=46,
        tx_type=InventoryTxType.RECEIPT,
        reference_type="receipt",
        reference_id=receipt.id,
        reason="Existing receipt",
        actor="fixture",
    )
    db.add_all(
        [
            ReceiptEvent(
                receipt_id=receipt.id, event_type="RECEIVED", quantity_received=2, actor="fixture"
            ),
            InventoryBalance(
                sku_id=receipt.sku_id, location_id=receipt.location_id, on_hand_qty=46
            ),
            movement,
        ]
    )
    return movement


@pytest.fixture()
def legacy_receiving(db_session: Session) -> tuple[PurchaseOrder, InventoryTransaction]:
    sku = Sku(sku_code="OLD-SKU", name="Test SKU")
    site = Location(code="OLD-SITE", name="Test Site")
    supplier = Supplier(code="OLD-SUP", name="Test Supplier")
    db_session.add_all([sku, site, supplier])
    db_session.flush()
    db_session.add(SkuLock(sku_id=sku.id))
    clock = now_utc()
    receipt = Receipt(
        receipt_code="OLD-PO-L1",
        sku_id=sku.id,
        location_id=site.id,
        quantity=2,
        expected_arrival_time=clock,
        original_expected_arrival_time=clock,
        status=ReceiptStatus.RECEIVED,
        received_at=clock,
        received_qty=2,
    )
    po = PurchaseOrder(
        po_number="OLD-PO", supplier_id=supplier.id, status=PurchaseOrderStatus.SUPPLIER_CONFIRMED
    )
    db_session.add_all([po, receipt])
    db_session.flush()
    movement = _post_fixture_receipt(db_session, receipt)
    db_session.add_all(
        [
            PurchaseOrderLine(
                purchase_order_id=po.id,
                sku_id=sku.id,
                location_id=site.id,
                ordered_qty=2,
                confirmed_qty=2,
                received_qty=0,
                expected_arrival_time=clock,
                receipt_id=receipt.id,
            ),
        ]
    )
    db_session.commit()
    return po, movement


def _physical_snapshot(db: Session) -> tuple[int | None, list[tuple[int, int, int]]]:
    return (
        db.scalar(select(InventoryBalance.on_hand_qty)),
        list(
            db.execute(
                select(
                    InventoryTransaction.id,
                    InventoryTransaction.delta_qty,
                    InventoryTransaction.balance_after,
                )
            ).tuples()
        ),
    )


def test_legacy_plan_apply_and_replay_only_change_procurement_metadata(
    db_session: Session, legacy_receiving: tuple[PurchaseOrder, InventoryTransaction]
) -> None:
    po, _ = legacy_receiving
    physical = _physical_snapshot(db_session)
    _, plan = plan_reconciliation(db_session, po.po_number)
    assert plan.before == PurchaseOrderStatus.SUPPLIER_CONFIRMED
    assert plan.after == PurchaseOrderStatus.RECEIVED
    assert plan.corrections[0].before == 0 and plan.corrections[0].after == 2
    assert po.lines[0].received_qty == 0
    db_session.rollback()

    assert apply_reconciliation(db_session, plan, _ACTOR)
    db_session.commit()
    assert po.status == PurchaseOrderStatus.RECEIVED
    assert po.lines[0].received_qty == 2 and po.version == plan.version + 1
    assert not apply_reconciliation(db_session, plan, _ACTOR)
    assert _physical_snapshot(db_session) == physical
    assert (
        db_session.scalar(
            select(func.count())
            .select_from(AuditLog)
            .where(AuditLog.action == "PO_RECEIPT_RECONCILE")
        )
        == 1
    )


@pytest.mark.parametrize("condition", ["ledger_mismatch", "old_cancel", "stale_plan"])
def test_reconciliation_refuses_unproven_or_stale_repairs(
    db_session: Session,
    legacy_receiving: tuple[PurchaseOrder, InventoryTransaction],
    condition: str,
) -> None:
    po, movement = legacy_receiving
    _, plan = plan_reconciliation(db_session, po.po_number)
    if condition == "ledger_mismatch":
        movement.delta_qty = 1
    elif condition == "old_cancel":
        po.status = PurchaseOrderStatus.CANCELED
    else:
        plan = replace(plan, version=plan.version + 1)
    db_session.commit()
    with pytest.raises(ConflictError):
        apply_reconciliation(db_session, plan, _ACTOR)
    assert po.lines[0].received_qty == 0
    assert db_session.scalar(select(InventoryBalance.on_hand_qty)) == 46
    assert not db_session.scalar(select(func.count()).select_from(AuditLog))
