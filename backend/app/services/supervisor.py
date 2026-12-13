from typing import Any

from sqlalchemy.orm import Session

from app.core.clock import business_date, now_utc
from app.repositories import supervisor as repo
from app.services.exceptions import exception_display_messages
from app.services.outbound import read_outbound_orders
from app.services.supervisor_metrics import (
    collect_demand,
    collect_exceptions,
    collect_history,
    collect_inbound,
    collect_inventory,
    collect_readiness,
)
from app.services.supervisor_state import DashboardFilters as DashboardFilters
from app.services.supervisor_state import (
    WarehouseMetrics,
    assemble_order_slices,
    matching_issues,
    scope_orders,
)
from app.services.supervisor_view import dashboard_payload, issue_item


def dashboard_snapshot(db: Session, filters: DashboardFilters) -> dict[str, Any]:
    now = now_utc()
    locations, skus = repo.read_catalog(db)
    warehouses = {key: WarehouseMetrics() for key in locations if filters.location_matches(key)}
    unassigned = WarehouseMetrics()
    line_slices = assemble_order_slices(
        repo.read_line_records(db), repo.read_allocation_locations(db)
    )
    issues = matching_issues(repo.read_open_issues(db), line_slices, skus, filters)
    scope = scope_orders(line_slices, issues, filters)
    readiness = collect_readiness(read_outbound_orders(db), scope, warehouses)
    collect_inventory(repo.read_balances(db), warehouses, skus, scope, readiness.reserved_by_pair)
    demand = collect_demand(scope, warehouses, unassigned, skus)
    inbound = collect_inbound(repo.read_receipts(db), warehouses, locations, skus, scope, now)
    collect_exceptions(issues, warehouses, unassigned)
    begin = (filters.issue_page - 1) * filters.issue_page_size
    issue_rows = issues[begin : begin + filters.issue_page_size]
    issue_messages = exception_display_messages(
        db, [(exc, info.order, sku) for exc, info, sku in issue_rows]
    )
    issue_items = [
        issue_item(
            row, locations, readiness.ready_by_line, inbound.receipt_lookup, issue_messages, now
        )
        for row in issue_rows
    ]
    shipments, transactions = repo.read_movements(db)
    history = collect_history(shipments, transactions, scope, skus, business_date(now))
    return dashboard_payload(
        filters,
        now,
        locations,
        skus,
        warehouses,
        unassigned,
        issues,
        issue_items,
        demand,
        readiness,
        inbound,
        history,
    )
