from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.auth import User
from app.core.errors import ConflictError, NotFoundError, UnprocessableError
from app.models.supply import InventoryBalance, InventoryTxType
from app.repositories.catalog import LocationRepository, SkuRepository
from app.repositories.supply import InventoryRepository, lock_skus
from app.schemas.supply import InventoryAdjustRequest
from app.services.audit import record_audit
from app.services.planning import recompute_skus


class InventoryService:
    """Business logic for on-hand inventory balances and adjustment ledger."""

    def __init__(self, db: Session) -> None:
        self.db = db
        self.inv_repo = InventoryRepository(db)
        self.sku_repo = SkuRepository(db)
        self.loc_repo = LocationRepository(db)

    def list_balances(
        self, sku_id: int | None = None, location_id: int | None = None
    ) -> list[InventoryBalance]:
        return self.inv_repo.list_balances(sku_id=sku_id, location_id=location_id)

    def adjust_inventory(self, data: InventoryAdjustRequest, user: User) -> InventoryBalance:
        """Adjust on-hand inventory atomically under per-SKU lock and append ledger entry."""
        if not self.sku_repo.get_by_id(data.sku_id):
            raise NotFoundError(f"SKU {data.sku_id} not found")
        if not self.loc_repo.get_by_id(data.location_id):
            raise NotFoundError(f"Location {data.location_id} not found")

        lock_skus(self.db, [data.sku_id])
        bal = self.db.scalar(
            select(InventoryBalance)
            .where(
                InventoryBalance.sku_id == data.sku_id,
                InventoryBalance.location_id == data.location_id,
            )
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        before_qty = bal.on_hand_qty if bal is not None else 0
        if bal is None:
            if data.version not in (0, 1):
                raise ConflictError(
                    "Inventory balance version mismatch", details={"current_version": 0}
                )
            if data.delta_qty < 0:
                raise UnprocessableError("Inventory adjustment cannot make on-hand negative")
            bal = self.inv_repo.create_balance(data.sku_id, data.location_id, data.delta_qty)
        else:
            if bal.version != data.version:
                raise ConflictError(
                    "Inventory balance version mismatch — review the latest version",
                    details={"current_version": bal.version},
                )
            new_qty = bal.on_hand_qty + data.delta_qty
            if new_qty < 0:
                raise UnprocessableError("Inventory adjustment cannot make on-hand negative")
            bal.on_hand_qty = new_qty
            bal.version += 1

        self.inv_repo.add_transaction(
            sku_id=data.sku_id,
            location_id=data.location_id,
            delta_qty=data.delta_qty,
            balance_after=bal.on_hand_qty,
            tx_type=InventoryTxType.ADJUSTMENT,
            reason=data.reason,
            actor=user.username,
        )
        record_audit(
            self.db,
            user=user,
            action="INVENTORY_ADJUST",
            entity_type="inventory_balance",
            entity_id=bal.id,
            before_json={"on_hand_qty": before_qty},
            after_json={"on_hand_qty": bal.on_hand_qty},
            reason=data.reason,
        )
        recompute_skus(self.db, [data.sku_id])
        return bal
