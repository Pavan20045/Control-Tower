# Testing Guide

## Backend (`pytest` against MySQL `scp_test`)
- `tests/unit/test_allocation.py` (20 tests): tie-breakers, partial/backorder, receipt ETA/code, overdue receipts, preferred location, drafts, determinism.
- `tests/unit/test_atp.py` (2 tests): cumulative ATP buckets, draft exclusion.
- `tests/api/test_health.py` (1 test): `GET /api/v1/health` DB check + `X-Request-ID`.
- `tests/api/test_catalog.py` (3 tests): SKU/Location CRUD, `sku_locks`, idempotency, parallel create race, RBAC.
- `tests/api/test_errors.py` (3 tests): MySQL `IntegrityError` 1062->409, 1452->422, other->500.
- `tests/api/test_supply.py` (9 tests): inventory adjust, negative guard, receipt lifecycle, idempotent receive, parallel receives/adjusts, `audit_log`.
- `tests/api/test_orders.py` (22 tests): order CRUD, confirm/release/ship/cancel, line edits, recompute, parallel confirms/edits, bulk, ATP.
- `tests/api/test_exceptions.py` (18 tests): all 5 exception types, lifecycle, expedite, reassign, override, split-shipment, audit logs.
- `tests/api/test_bugfixes.py` (5 tests): `READ COMMITTED` concurrent receive+adjust & confirm+adjust, on-hand-only ship, duplicate `line_id`, `PARTIALLY_SHIPPED -> SHIPPED`.
- `tests/api/test_order_search.py` (5 tests): `q` wildcard escaping, filters, `date_field`, sorts (nulls last), pagination, 422s.
- `tests/api/test_ai.py` (11 tests): planner note parse/preview/confirm, stale version/plan 409, rollback, summary, retries, breaker, 429, 502/503.
- `tests/api/test_timeline.py` (1 test): `GET /skus/{id}/timeline` ordering & backorders.
- `tests/api/test_seed.py` (1 test): repeatable seed & all 5 exception types.
- `tests/api/test_hardening.py` (5 tests): bulk receipts, 20-thread stress test, recompute idempotency, multi-SKU parallel cancel/confirm, ledger sum invariant.

## Frontend (`vitest run`)
- `src/test/utils.test.ts` (6 tests): `Intl` formatting, `parseApiError`, `getAllowedOrderActions`.
- `src/test/orders.test.tsx` (2 tests): `useIdempotentKey`, `OrdersListPage` support RBAC & URL filters.
- `src/test/supply.test.tsx` (6 tests): negative inventory guard, receipt status actions, error/retry state.
