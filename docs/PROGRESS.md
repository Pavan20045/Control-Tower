# Project Progress — Supply Chain Order Promising & Inventory Control Tower

## Project Rules
- Stack only: FastAPI, SQLAlchemy, Alembic, MySQL 8, pytest, httpx; Frontend: React, TypeScript, Redux Toolkit, Vite. No other infrastructure.
- Layers: `routers` -> `services` -> `repositories`; `engine/` is pure.
- Every mutating `POST` needs `Idempotency-Key`. Updates check `version`. Mutations are audited. Lock `sku_locks` ascending. Isolation is `READ COMMITTED`.
- Files < 300 lines, functions < 50 lines. No unused code. No secrets in code or docs.

## Phase Status

| Phase | Name | Status | Commit |
|---|---|---|---|
| 0 | Plan (schema, endpoints, state machines) | Done | — |
| 1 | Backend skeleton (FastAPI, DB, Alembic, auth, logging, health) | Done | `82ddb63`, `9d21fa8` |
| 2 | Catalog & Network (SKUs, Locations, `sku_locks`, idempotency) | Done | `8319305`, `8bcf422` |
| 3 | Supply (balances, ledger, receipts, `audit_log`) | Done | `f2a379b`, `0fbb854`, `036afea` |
| 4 | Pure Allocation & ATP Engine | Done | `ef4d320` |
| 5 | Orders (CRUD, lines, state machine, recompute, `line_plans` + `allocations`) | Done | `b713e99` |
| 6 | Exceptions & Planner Actions + Audit Log | Done | (pending commit) |
| 7 | Search, Filters, Sorting, Pagination | Done | (pending commit) |
| 8 | AI Features (provider interface, mock, resilience, preview/confirm, summary) | Done | (pending commit) |
| 9A | Frontend Foundation & Orders (`/orders`, `/orders/:id`, `GET /skus/{id}/timeline`) | Done | (pending commit) |
| 9B | Frontend Supply Management (`/supply`: On-Hand Inventory & Inbound Receipts) | Done | (pending commit) |
| 9C | Frontend Remaining Pages (SKUs, Locations, Exceptions, AI Review, Audit Log) | **Next** | — |
| 10 | Seed Data Script (`backend/scripts/seed.py`) | Done | (pending commit) |
| 11 | Hardening (`POST /receipts/bulk`, concurrency & invariant tests) | Done | (pending commit) |
| 12 | Documentation (`README.md` + `docs/`) | Done | (this commit) |

---

## Completed Phases Summary

- **Phases 1–5**: Core FastAPI skeleton, Catalog (`skus`, `sku_locks`, `locations`), Supply (`inventory_balances`, `inventory_transactions`, `receipts`, `receipt_events`, `audit_log`), Pure deterministic allocation & ATP engine (`app/engine/`), Orders + `RecomputeService` (`line_plans`, `allocations`, `shipments`).
- **Phase 6**: `order_exceptions` lifecycle (`services/exceptions.py`), planner actions (`services/actions.py`, `routers/exceptions.py`), and `GET /audit-logs`.
- **Phase 7**: `READ COMMITTED` isolation, ship & line-completion fixes, and DB-side order search/filter/sort/pagination (`repositories/order_search.py`).
- **Phase 8**: `ai_interactions` + `ai_proposals` (`models/ai.py`), provider + resilience (`app/ai/`), savepoint preview & version/plan-guarded confirm (`services/ai_preview.py`, `services/ai_proposals.py`), advisory exception summary (`services/ai_summary.py`), and `routers/ai.py`.

---

## Tests & Setup

**Current tests**: `106 passed` backend (`84` API tests against MySQL `scp_test` + `22` unit tests) + `14 passed` frontend (Vitest).

```powershell
# Seed (development only, from backend/)
Push-Location backend; .\.venv\Scripts\python -m scripts.seed; Pop-Location
```

```powershell
# Verify
backend\.venv\Scripts\ruff check backend\app backend\tests
backend\.venv\Scripts\ruff format --check backend\app backend\tests
backend\.venv\Scripts\mypy backend\app backend\tests --config-file backend\pyproject.toml
$env:TEST_DATABASE_URL="mysql+pymysql://scp_user:<password>@localhost:3306/scp_test"
backend\.venv\Scripts\pytest backend\tests
```

## Remaining Phases
- **Phase 9**: Frontend (Vite + React + TS + Redux Toolkit)
- **Phase 10**: Seed Data Script (one-command reset + seed)
- **Phase 11**: Hardening (concurrent edits, bulk endpoints)
- **Phase 12**: Documentation (`README.md` + `docs/`)


## Phase 9C — Exceptions, AI Review, SKUs, Locations, Audit (Done)
- **Exceptions (`/exceptions`)**: URL-synced filters (`status`, `type`, `priority`, `page`), planner actions (`Expedite`, `Reassign`, `Override Date`, `Split`), `Explain` button (`POST /ai/orders/{id}/exception-summary`, labeled "Advisory only").
- **AI Review (`/ai`)**: planner-only, `aiFlowReducer` state machine (`idle`, `generating`, `preview`, `confirming`, `applied`, `rejected`, `stale`, `error`), 409 stale handling, past proposals list.
- **SKUs & Locations (`/skus`, `/skus/:id`, `/locations`, `/locations/:id`)**: list + detail pages, planner create/edit forms with `version` & 409/422 handling, `SkuTimelinePanel` on SKU detail.
- **Audit Log (`/audit`)**: URL-synced filters (`entity_type`, `entity_id`, `action`, `page`), expandable before/after JSON.
- **Tests**: 23/23 Vitest tests passing (`eslint`, `prettier --check`, `tsc -b && vite build` clean); 106/106 backend pytest passing. Browser E2E: NOT EXECUTED.
