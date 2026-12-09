from sqlalchemy.orm import Session

from app.core.auth import User
from app.core.errors import ConflictError, NotFoundError
from app.models.catalog import Location, Sku
from app.repositories.catalog import LocationRepository, SkuRepository
from app.schemas.catalog import LocationCreate, LocationUpdate, SkuCreate, SkuUpdate
from app.services.audit import record_audit


class SkuService:
    """Business logic for SKU catalog management."""

    def __init__(self, db: Session) -> None:
        self.db = db
        self.repo = SkuRepository(db)

    def list_skus(self) -> list[Sku]:
        """Return all SKUs ordered by sku_code."""
        return self.repo.list_all()

    def get_sku(self, sku_id: int) -> Sku:
        """Fetch a single SKU by ID or raise NotFoundError."""
        sku = self.repo.get_by_id(sku_id)
        if not sku:
            raise NotFoundError(f"SKU {sku_id} not found")
        return sku

    def create_sku(self, data: SkuCreate, user: User) -> Sku:
        """Create a SKU and its sku_locks row; reject duplicate sku_code with 409."""
        if self.repo.get_by_code(data.sku_code) is not None:
            raise ConflictError(f"SKU with code '{data.sku_code}' already exists")
        sku = self.repo.create(
            sku_code=data.sku_code,
            name=data.name,
            unit_of_measure=data.unit_of_measure,
            lead_time_days=data.lead_time_days,
        )
        record_audit(
            self.db,
            user=user,
            action="SKU_CREATE",
            entity_type="sku",
            entity_id=sku.id,
            after_json={"sku_code": sku.sku_code, "name": sku.name},
        )
        return sku

    def update_sku(self, sku_id: int, data: SkuUpdate, user: User) -> Sku:
        """Update a SKU with optimistic concurrency version check."""
        sku = self.get_sku(sku_id)
        if sku.version != data.version:
            raise ConflictError(
                "SKU version mismatch — review the latest version",
                details={"current_version": sku.version},
            )
        before = {
            "name": sku.name,
            "unit_of_measure": sku.unit_of_measure,
            "lead_time_days": sku.lead_time_days,
        }
        if data.name is not None:
            sku.name = data.name
        if data.unit_of_measure is not None:
            sku.unit_of_measure = data.unit_of_measure
        if data.lead_time_days is not None:
            sku.lead_time_days = data.lead_time_days
        sku.version += 1
        record_audit(
            self.db,
            user=user,
            action="SKU_UPDATE",
            entity_type="sku",
            entity_id=sku.id,
            before_json=before,
            after_json={
                "name": sku.name,
                "unit_of_measure": sku.unit_of_measure,
                "lead_time_days": sku.lead_time_days,
            },
        )
        self.db.commit()
        self.db.refresh(sku)
        return sku


class LocationService:
    """Business logic for fulfillment location management."""

    def __init__(self, db: Session) -> None:
        self.db = db
        self.repo = LocationRepository(db)

    def list_locations(self) -> list[Location]:
        """Return all locations ordered by code."""
        return self.repo.list_all()

    def get_location(self, location_id: int) -> Location:
        """Fetch a single location by ID or raise NotFoundError."""
        loc = self.repo.get_by_id(location_id)
        if not loc:
            raise NotFoundError(f"Location {location_id} not found")
        return loc

    def create_location(self, data: LocationCreate, user: User) -> Location:
        """Create a location; reject duplicate code with 409."""
        if self.repo.get_by_code(data.code) is not None:
            raise ConflictError(f"Location with code '{data.code}' already exists")
        loc = self.repo.create(code=data.code, name=data.name, timezone=data.timezone)
        record_audit(
            self.db,
            user=user,
            action="LOCATION_CREATE",
            entity_type="location",
            entity_id=loc.id,
            after_json={"code": loc.code, "name": loc.name, "timezone": loc.timezone},
        )
        return loc

    def update_location(self, location_id: int, data: LocationUpdate, user: User) -> Location:
        """Update a location with optimistic concurrency version check."""
        loc = self.get_location(location_id)
        if loc.version != data.version:
            raise ConflictError(
                "Location version mismatch — review the latest version",
                details={"current_version": loc.version},
            )
        before = {"name": loc.name, "timezone": loc.timezone}
        if data.name is not None:
            loc.name = data.name
        if data.timezone is not None:
            loc.timezone = data.timezone
        loc.version += 1
        record_audit(
            self.db,
            user=user,
            action="LOCATION_UPDATE",
            entity_type="location",
            entity_id=loc.id,
            before_json=before,
            after_json={"name": loc.name, "timezone": loc.timezone},
        )
        self.db.commit()
        self.db.refresh(loc)
        return loc
