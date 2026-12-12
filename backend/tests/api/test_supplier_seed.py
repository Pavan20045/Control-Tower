import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.models.catalog import Sku
from app.models.procurement import PurchaseOrder, Supplier
from scripts.sample_data import SKUS
from scripts.seed_suppliers import demo_supplier_catalog, seed_demo_suppliers

SUPPORT = {"Authorization": "Bearer support-token"}


def _add_sample_skus(db: Session, *, omit: int | None = None) -> dict[str, int]:
    skus = [
        Sku(sku_code=f"SKU-{number}", name=name, lead_time_days=days)
        for number, name, _uom, days, _quantities in SKUS
        if number != omit
    ]
    db.add_all(skus)
    db.flush()
    return {sku.sku_code: sku.id for sku in skus}


def test_supplier_seed_is_additive_and_covered(client: TestClient, db_session: Session) -> None:
    sku_ids = _add_sample_skus(db_session)
    original = Supplier(
        code="CUSTOM", name="Unrelated supplier", contact_email="ops@custom.example"
    )
    db_session.add(original)
    db_session.flush()
    original_id = original.id
    assert seed_demo_suppliers(db_session) == 12
    db_session.commit()
    assert seed_demo_suppliers(db_session) == 0
    assert db_session.scalar(select(PurchaseOrder)) is None
    response = client.get("/api/v1/suppliers", headers=SUPPORT)
    assert response.status_code == 200, response.text
    suppliers = {s["code"]: s for s in response.json()}
    assert len(suppliers) == 13
    assert suppliers["CUSTOM"]["id"] == original_id
    assert suppliers["CUSTOM"]["name"] == original.name
    assert not suppliers["CUSTOM"]["sku_links"]
    sku_coverage: set[int] = set()
    total_links = 0
    for entry in demo_supplier_catalog():
        actual = suppliers[entry["code"]]
        assert actual["name"] == entry["name"]
        assert actual["contact_email"] == entry["contact_email"]
        assert actual["contact_phone"] == entry["contact_phone"]
        expected = {(sku_ids[link["sku_code"]], link["lead_time_days"]) for link in entry["skus"]}
        links = {(link["sku_id"], link["lead_time_days"]) for link in actual["sku_links"]}
        assert links == expected
        sku_coverage.update(sku for sku, _days in links)
        total_links += len(links)
    assert total_links == 32
    assert sku_coverage == set(sku_ids.values())


@pytest.mark.parametrize("case", ["code_collision", "wrong_link", "missing_sku"])
def test_supplier_seed_aborts_conflicts_without_writes(db_session: Session, case: str) -> None:
    _add_sample_skus(db_session, omit=1001 if case == "missing_sku" else None)
    if case in ("code_collision", "wrong_link"):
        first = demo_supplier_catalog()[0]
        db_session.add(
            Supplier(
                code=first["code"],
                name="Existing organization" if case == "code_collision" else first["name"],
                contact_email=first["contact_email"],
                contact_phone=first["contact_phone"],
            )
        )
        db_session.flush()
    with pytest.raises(ValueError, match="no changes were made"):
        seed_demo_suppliers(db_session)
    existing = db_session.scalars(select(Supplier).options(selectinload(Supplier.sku_links))).all()
    if case == "missing_sku":
        assert not existing
    else:
        assert len(existing) == 1
        assert existing[0].code == "DEMO-BOM-01"
        assert not existing[0].sku_links
