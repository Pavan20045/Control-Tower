"""Add only the synthetic demo supplier catalog; never reset an existing database."""

import argparse
import json
from pathlib import Path
from typing import TypedDict

from sqlalchemy import func, select
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session, selectinload

from app.core.auth import Role, User
from app.core.config import settings
from app.core.database import SessionLocal
from app.models.catalog import Sku
from app.models.procurement import Supplier
from app.schemas.procurement import SupplierCreate, SupplierSkuInput
from app.services.procurement import ProcurementService
from scripts.sample_data import SUPPLIERS

SEED_ACTOR = User(username="seed", role=Role.PLANNER)


class SeedLink(TypedDict):
    sku_code: str
    lead_time_days: int


class SeedSupplier(TypedDict):
    code: str
    name: str
    contact_email: str
    contact_phone: str
    skus: list[SeedLink]


def demo_supplier_catalog() -> list[SeedSupplier]:
    return [
        {
            "code": f"DEMO-{code}",
            "name": name,
            "contact_email": f"orders@{domain}.example",
            "contact_phone": f"+91 (demo) ext. {2101 + index}",
            "skus": [{"sku_code": f"SKU-{sku}", "lead_time_days": days} for sku, days in links],
        }
        for index, (code, name, domain, links) in enumerate(SUPPLIERS)
    ]


def seed_demo_suppliers(db: Session) -> int:
    """The caller owns the transaction. Exact matches are no-ops; conflicts abort."""
    catalog = demo_supplier_catalog()
    required = {link["sku_code"] for entry in catalog for link in entry["skus"]}
    sku_ids = {
        sku.sku_code: sku.id for sku in db.scalars(select(Sku).where(Sku.sku_code.in_(required)))
    }
    if required != sku_ids.keys():
        raise ValueError("Supplier seed requires all demo SKUs; no changes were made.")

    existing = list(
        db.scalars(
            select(Supplier)
            .options(selectinload(Supplier.sku_links))
            .where(func.upper(Supplier.code).in_([entry["code"] for entry in catalog]))
        )
    )
    by_code = {supplier.code.upper(): supplier for supplier in existing}
    if len(by_code) != len(existing):
        raise ValueError("Conflicting case variants of a demo supplier code.")

    new: list[SupplierCreate] = []
    for entry in catalog:
        links = [
            SupplierSkuInput(
                sku_id=sku_ids[link["sku_code"]], lead_time_days=link["lead_time_days"]
            )
            for link in entry["skus"]
        ]
        prior = by_code.get(entry["code"])
        if prior is None:
            new.append(
                SupplierCreate(
                    code=entry["code"],
                    name=entry["name"],
                    contact_email=entry["contact_email"],
                    contact_phone=entry["contact_phone"],
                    skus=links,
                )
            )
            continue
        if (
            prior.code != entry["code"]
            or prior.name != entry["name"]
            or prior.contact_email != entry["contact_email"]
            or prior.contact_phone != entry["contact_phone"]
            or {(link.sku_id, link.lead_time_days) for link in prior.sku_links}
            != {(link.sku_id, link.lead_time_days) for link in links}
        ):
            raise ValueError(f"Existing supplier {entry['code']} differs; no changes were made.")
    for payload in new:
        ProcurementService(db).create_supplier(payload, SEED_ACTOR)
    return len(new)


def render_hosted_sql() -> str:
    template = Path(__file__).with_name("deployment") / "supplier_catalog_seed.sql"
    return template.read_text(encoding="utf-8").replace(
        "__DEMO_SUPPLIER_CATALOG__", json.dumps(demo_supplier_catalog(), separators=(",", ":"))
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--render-hosted-sql",
        action="store_true",
        help="Print guarded Supabase SQL without connecting to a database",
    )
    if parser.parse_args().render_hosted_sql:
        print(render_hosted_sql())
        return

    url = make_url(settings.database_url)
    if (
        not settings.local_demo
        or url.get_backend_name() != "mysql"
        or url.host not in {"localhost", "127.0.0.1", "::1"}
    ):
        raise SystemExit("Refusing direct hosted writes. Use the reviewed SQL for Supabase.")
    with SessionLocal.begin() as db:
        count = seed_demo_suppliers(db)
    print(f"Created {count} synthetic suppliers. No existing supplier records were changed.")


if __name__ == "__main__":
    main()
