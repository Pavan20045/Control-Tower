# Architectural & Design Decisions

1. **Separate `line_plans` and `allocations` tables**: `line_plans` stores one summary row per active `order_line_id` (`planned_location_id`, `allocated_qty`, `backordered_qty`, `promised_ship_date`, `promise_reason`, `computed_at`); `allocations` stores one row per supply source (`ON_HAND` or `RECEIPT`, `receipt_id`, `location_id`, `qty`, `available_date`) so delayed/canceled receipt exceptions can be derived directly.
2. **No `is_preview` column**: `DRAFT` previews and AI dry-runs are computed in memory by the pure engine and never persisted.
3. **Deadlock-free per-SKU locking**: `sku_locks` row is created in the same transaction as `Sku`. Multi-SKU transactions lock `sku_locks` in ascending `sku_id` order (`SELECT ... FOR UPDATE`).
4. **Locking reads under MySQL `REPEATABLE READ`**: After acquiring `sku_locks`, services re-read mutable rows (`Receipt`, `InventoryBalance`) using `.with_for_update().execution_options(populate_existing=True)` so parallel transactions always observe the latest committed state.
5. **Universal Idempotency & Optimistic Concurrency**: Every mutating `POST` requires `Idempotency-Key` (`400` if missing, `422` on payload mismatch, `idempotency_keys` written in the same transaction). Every update/transition requires `version` (`409` on stale).
6. **Idempotent Receipt Receive**: `POST /receipts/{id}/receive` checks `status == RECEIVED` after locking and returns `200` with the original result *before* checking `version` or other fields, so a second receive never returns `409` or double-counts.
7. **Receipt `IN_TRANSIT` Transition**: Added `POST /receipts/{id}/ship-in-transit` (`PLANNED -> IN_TRANSIT`, requires `version` + `Idempotency-Key`).
8. **Order State Machine**: `DRAFT -> CONFIRMED` (`confirm`), `CONFIRMED -> FULFILLING` (`release`), `FULFILLING -> PARTIALLY_SHIPPED | SHIPPED` (`ship`), `PARTIALLY_SHIPPED -> SHIPPED` (`ship`). `CANCELED` allowed from `DRAFT`, `CONFIRMED`, `FULFILLING`, and `PARTIALLY_SHIPPED` (cancels remainder and releases supply).
9. **AI Proposal Version Guard**: AI proposals store `entity_versions` for all affected entities; `confirm` returns `409` if any version changed.
10. **Exception Lifecycle**: `order_exceptions` are upserted by `(order_line_id, exception_type)` with `first_detected_at` and `resolved_at` instead of being deleted.
11. **`receipt_events` Constraint**: Keeps only `UNIQUE(receipt_id, event_type)`.
12. **Preferred Location & Soft Deletes**: Line `preferred_location_id` overrides order `preferred_location_id`. Line deletes are soft deletes (`canceled_at`). `requested_qty` cannot drop below `shipped_qty` (`422`); engine allocates `requested_qty - shipped_qty`.
13. **Date vs Datetime**: `requested_ship_date`, `promised_ship_date`, and `manual_promised_date` use `DATE`; event timestamps use `DATETIME` UTC.
14. **Negative Inventory Guard**: Adjustments that would make `on_hand_qty < 0` return `422` and write no ledger row.
15. **Bulk Atomicity & ATP**: Bulk endpoints execute all-or-nothing in one transaction. `GET /api/v1/atp?sku_id=&location_id=` returns time-phased cumulative ATP buckets.
16. **RBAC**: `planner` has full access; `support` has read-only (`GET`) plus AI exception summary and customer drafts (`403` on other mutations).
17. **Narrow `IntegrityError` Mapping**: MySQL `1062` -> `409 Conflict`; `1452` -> `422 Unprocessable Entity`; other `IntegrityError` -> `500` and logged.
18. **Pure Engine Rules**: Explicit `today: date`, frozen dataclasses, zero I/O, one location per line (no cross-location splitting), `allocations` sorted by `(line_id, available_date, source_type, receipt_id)`.
19. **READ COMMITTED Isolation**: Database engines use `READ COMMITTED` so concurrent transactions (receive + adjust, confirm + adjust) always read latest committed state after acquiring `sku_locks`.
20. **On-Hand Only Shipping & Line Completion**: `ship` and `split-shipment` only ship `ON_HAND` allocations; duplicate `line_id`s return `422`. Reducing/deleting lines on a `PARTIALLY_SHIPPED` order auto-transitions to `SHIPPED` when all active lines have `shipped_qty == requested_qty`.
21. **DB-Side Order Search & Sorting**: `GET /api/v1/orders` filters, sorts (`promised_date` nulls last, `risk`), and paginates in MySQL using subqueries; `%` and `_` in `q` are escaped.
22. **AI Safety & Savepoint Preview**: AI proposals never mutate state on creation/preview; preview runs inside `db.begin_nested()` and rolls back, storing `entity_versions` (orders, receipts, inventory balances). Confirm locks affected SKUs ascending and returns `409` if versions or resulting plans differ from preview.
23. **No Commit in Action Services**: Action services (`PlannerActionService`, `SupplyService.update_receipt`) flush but never commit; request boundaries (`run_idempotent` or router) commit.
24. **Frontend Foundation**: Vite + React + TypeScript strict + Redux Toolkit (RTK Query for server state, `authSlice` for role switch) + React Router lazy-loaded routes + plain CSS modules with 2-layer `tokens.css` and self-hosted `@fontsource/source-sans-3`.
25. **SKU Timeline Endpoint**: `GET /api/v1/skus/{id}/timeline` is read-only without locks; backorders have `date: null`, sort last, and do not affect `running_balance`.
26. **Empty Locations Guard in Engine**: `_choose_location` returns `None` when no locations exist in the catalog, and `allocate_sku` emits a backordered `LinePlan` with `planned_location_id=None` instead of raising `IndexError`.
