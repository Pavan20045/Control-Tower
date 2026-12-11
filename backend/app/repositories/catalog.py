from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.db_identifiers import identifier_matches
from app.models.catalog import Location, Sku, SkuLock


class SkuRepository:
    """Database access for SKUs and per-SKU lock rows."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def list_all(self) -> list[Sku]:
        return list(self.db.scalars(select(Sku).order_by(Sku.sku_code.asc())))

    def get_by_id(self, sku_id: int) -> Sku | None:
        return self.db.get(Sku, sku_id)

    def get_by_code(self, sku_code: str) -> Sku | None:
        return self.db.scalar(
            select(Sku).where(identifier_matches(self.db, Sku.sku_code, sku_code))
        )

    def create(
        self,
        sku_code: str,
        name: str,
        unit_of_measure: str | None,
        lead_time_days: int,
    ) -> Sku:
        sku = Sku(
            sku_code=sku_code,
            name=name,
            unit_of_measure=unit_of_measure,
            lead_time_days=lead_time_days,
        )
        self.db.add(sku)
        self.db.flush()
        # Create dedicated lock row in the same transaction as the SKU.
        self.db.add(SkuLock(sku_id=sku.id))
        return sku


class LocationRepository:
    """Database access for fulfillment locations."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def list_all(self) -> list[Location]:
        return list(self.db.scalars(select(Location).order_by(Location.code.asc())))

    def get_by_id(self, location_id: int) -> Location | None:
        return self.db.get(Location, location_id)

    def get_by_code(self, code: str) -> Location | None:
        return self.db.scalar(
            select(Location).where(identifier_matches(self.db, Location.code, code))
        )

    def create(self, code: str, name: str, timezone: str) -> Location:
        loc = Location(code=code, name=name, timezone=timezone)
        self.db.add(loc)
        self.db.flush()
        return loc
