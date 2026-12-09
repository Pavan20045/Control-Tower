from sqlalchemy.orm import Session

from app.core.errors import ConflictError, NotFoundError
from app.models.catalog import Location, Sku
from app.repositories.catalog import LocationRepository, SkuRepository
from app.schemas.catalog import LocationCreate, LocationUpdate, SkuCreate, SkuUpdate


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

    def create_sku(self, data: SkuCreate) -> Sku:
        """Create a SKU and its sku_locks row; reject duplicate sku_code with 409."""
        if self.repo.get_by_code(data.sku_code) is not None:
            raise ConflictError(f"SKU with code '{data.sku_code}' already exists")
        return self.repo.create(
            sku_code=data.sku_code,
            name=data.name,
            unit_of_measure=data.unit_of_measure,
            lead_time_days=data.lead_time_days,
        )

    def update_sku(self, sku_id: int, data: SkuUpdate) -> Sku:
        """Update a SKU with optimistic concurrency version check."""
        sku = self.get_sku(sku_id)
        if sku.version != data.version:
            raise ConflictError(
                "SKU version mismatch — review the latest version",
                details={"current_version": sku.version},
            )
        if data.name is not None:
            sku.name = data.name
        if data.unit_of_measure is not None:
            sku.unit_of_measure = data.unit_of_measure
        if data.lead_time_days is not None:
            sku.lead_time_days = data.lead_time_days
        sku.version += 1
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

    def create_location(self, data: LocationCreate) -> Location:
        """Create a location; reject duplicate code with 409."""
        if self.repo.get_by_code(data.code) is not None:
            raise ConflictError(f"Location with code '{data.code}' already exists")
        return self.repo.create(code=data.code, name=data.name, timezone=data.timezone)

    def update_location(self, location_id: int, data: LocationUpdate) -> Location:
        """Update a location with optimistic concurrency version check."""
        loc = self.get_location(location_id)
        if loc.version != data.version:
            raise ConflictError(
                "Location version mismatch — review the latest version",
                details={"current_version": loc.version},
            )
        if data.name is not None:
            loc.name = data.name
        if data.timezone is not None:
            loc.timezone = data.timezone
        loc.version += 1
        self.db.commit()
        self.db.refresh(loc)
        return loc
