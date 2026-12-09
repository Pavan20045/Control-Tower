# Project Progress — Supply Chain Order Promising & Inventory Control Tower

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
| 8 | AI Features (provider interface, mock, resilience, confirm flow) | **Next** | — |
| 9 | Frontend (Vite + React + TS + Redux Toolkit) | Pending | — |
| 10 | Seed Data Script (one-command reset + seed) | Pending | — |
| 11 | Hardening (concurrent edits, bulk endpoints) | Pending | — |
| 12 | Documentation (`README.md` + `docs/`) | Pending | — |

---

## Completed Phases Summary

- **Phase 1**: FastAPI app (`app/main.py`), env `Settings` (`app/core/config.py`), SQLAlchemy + MySQL (`app/core/database.py`), Bearer auth stub (`app/core/auth.py`), structured JSON logging + `X-Request-ID` (`app/core/logging.py`), centralized `DomainError` + `IntegrityError` mapping (`app/core/errors.py`), `GET /api/v1/health` (`SELECT 1`), MySQL `scp_test` pytest fixture (`tests/conftest.py`).
- **Phase 2**: `skus`, `sku_locks`, `locations`, `idempotency_keys` (`app/models/catalog.py`, `app/models/idempotency.py`), `run_idempotent` (`app/services/idempotency.py`), CRUD routers (`app/routers/skus.py`, `app/routers/locations.py`) with `version` optimistic locking and `planner`/`support` RBAC.
- **Phase 3**: `inventory_balances`, `inventory_transactions`, `receipts`, `receipt_events`, `audit_log` (`app/models/supply.py`, `app/models/audit.py`), `lock_skus` (`SELECT ... FOR UPDATE`), `record_audit` (`app/services/audit.py`), `SupplyService` + `app/routers/supply.py` (adjust, create, edit, `ship-in-transit`, idempotent `receive`, `cancel`).
- **Phase 4**: Pure deterministic engine (`app/engine/types.py`, `app/engine/reasons.py`, `app/engine/allocation.py`, `app/engine/atp.py`) with 22 unit tests and `docs/ALLOCATION_ENGINE.md`.

---

## Tests & Setup

**Current tests**: `88 passed` (`66` API tests against MySQL `scp_test` + `22` unit tests).

```powershell
# Setup
python -m venv backend\.venv
backend\.venv\Scripts\pip install -e "backend[dev]"
copy .env.example .env  # set DATABASE_URL and TEST_DATABASE_URL

# Migrate & Run
Push-Location backend; .\.venv\Scripts\alembic upgrade head; Pop-Location
backend\.venv\Scripts\uvicorn app.main:app --app-dir backend --reload

# Verify
backend\.venv\Scripts\ruff check backend\app backend\tests
backend\.venv\Scripts\ruff format --check backend\app backend\tests
backend\.venv\Scripts\mypy backend\app backend\tests --config-file backend\pyproject.toml
$env:TEST_DATABASE_URL="mysql+pymysql://scp_user:<password>@localhost:3306/scp_test"
backend\.venv\Scripts\pytest backend\tests
```

---

## Next Step: Phase 5 (Orders)
Implement `orders`, `order_lines`, `line_plans`, `allocations`, and `shipments` tables + migrations, `OrderService` + `RecomputeService` (lock `sku_locks` ascending, replace `line_plans`/`allocations` atomically per SKU), state machine (`confirm`, `release`, `ship`, `cancel`), `Idempotency-Key` on all mutating `POST`s, `version` on all updates, and `audit_log` on every mutation.

## Known Gaps / TODOs
- GitHub remote not yet configured (`git remote add origin <YOUR_GITHUB_REPO_URL> ; git branch -M main ; git push -u origin main`).
- `GET /api/v1/atp` endpoint will be wired in Phase 5 alongside `RecomputeService`.
