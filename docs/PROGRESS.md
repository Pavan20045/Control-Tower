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

## Sample Data
- `O-2002` (6 on-hand), `O-2001` (4+2 `R-101`, `LATE_PROMISE`), `O-2003` (8 `R-101`), `O-2004` (30+5 `BACKORDER`/`LATE_PROMISE`).
- `O-3001` / `O-3002` (SKU-1011 tie-break), `O-4001`/`O-4003`/`O-4002` (`R-103` canceled), `O-5001`/`O-5002` (`R-102` delayed + CA preferred).
- `O-6001` (overdue `R-104`), `O-7001` (manual override `T+3`), `O-8001` (`HIGH_PRIORITY_SHORTAGE`), `O-1004..1007` (lifecycle), `O-9001..9003` (`DRAFT`).

## Bug Fix: AI Exception Summary Response Validation
- **Confirmed Root Cause**: `SUMMARY_SYSTEM_PROMPT` (`v1`) in `backend/app/services/ai_summary.py` requested JSON output without specifying the `ExceptionSummaryResponse` schema (`what_happened`, `current_plan`, `next_best_actions`), causing live Gemini (`gemini-3.5-flash-lite`) responses to fail Pydantic validation.
- **Fix & Reused Functionality**: Updated `SUMMARY_SYSTEM_PROMPT` (`v2`) with the exact schema, added a bounded 1-attempt schema-correction retry in `generate_exception_summary`, reused `extract_json_object`, `call_with_retry`, `ai_breaker`, `ai_limiter`, and `AiInteraction` logging, and returned a concise user-friendly 502 message.
- **Files Modified**: `backend/app/services/ai_summary.py`, `backend/tests/api/test_ai.py`, `docs/PROGRESS.md`.
- **Verification**:
  - Live AI (`openai` / `gemini-3.5-flash-lite`) on `O-8001`, `O-4003`, `O-5001`, `O-6001`: **PASSED** (all 4 returned grounded `what_happened`, `current_plan`, `next_best_actions`; DB rolled back).
  - Backend `pytest`: **PASSED** (109/109).
  - Frontend `eslint`, `prettier --check`, `vitest`, `tsc -b && vite build`: **PASSED** (23/23).
  - Browser E2E: **NOT EXECUTED**.

## AI Exception Summary: Context & Response Quality Improvement
- **Limitations Identified**: `ai_summary.py` previously sent raw `line_id`/`receipt_id` without `sku_code`, `product_name`, `location`, `competing_demand`, or `unallocated_on_hand_elsewhere`.
- **Changes**: Added `backend/app/services/ai_summary_context.py` (`build_summary_facts`), updated `SUMMARY_SYSTEM_PROMPT` (`v3`) in `backend/app/services/ai_summary.py`, updated `ExplainExceptionDialog` in `frontend/src/features/exceptions/ExceptionDialogs.tsx` (`whiteSpace: "pre-line"`), and added `test_summary_context_enriched_and_id_free` in `backend/tests/api/test_ai.py`.
- **Verification**:
  - Live AI (`openai` / `gemini-3.5-flash-lite`) on `O-2001`, `O-2004`, `O-3002`, `O-4003`, `O-5001`, `O-6001`, `O-7001`, `O-8001`: **PASSED**.
  - Backend `pytest` (`110/110`), `ruff`, `mypy`: **PASSED**.
  - Frontend `vitest` (`23/23`), `eslint`, `prettier`, `build`: **PASSED**.
  - Browser E2E: **NOT EXECUTED**.

## AI Exception Summary: Structured Presentation & Readability
- **Usability Issues Fixed**: Replaced comma-separated Current Plan paragraph and raw `null` values with a 7-section structured dialog (`Summary Header`, `What Happened`, `Current Fulfillment Plan` key-value table per SKU, `Fulfillment Breakdown` progress bar, `Active Exceptions`, `Recommended Actions`, `Advisory Notice`).
- **Backend**: Extended `ExceptionSummaryResponse` with deterministic `header`, `fulfillment_lines` (with percentages), and `active_exceptions` populated by `attach_deterministic_summary_data` in `ai_summary_context.py`; updated `SUMMARY_SYSTEM_PROMPT` (`v4`).
- **Frontend**: Added `ExceptionSummaryContent.tsx` and wired it into `ExplainExceptionDialog` (`ExceptionDialogs.tsx`) with `DD Month YYYY` date formatting and `"Not yet determined"` / `"Not specified"` labels.
- **Verification**:
  - Backend `pytest` (`110/110`), `ruff`, `mypy`: **PASSED**.
  - Frontend `vitest` (`23/23`), `eslint`, `prettier`, `build`: **PASSED**.
  - Browser E2E & screenshots: **NOT EXECUTED**.

## Bug Fix & Improvement: Reassign Location
- **Confirmed Root Cause**: `ExceptionsPage.tsx` passed a hardcoded `orderVersion={1}` to `ReassignDialog` (`LineActionsDialogs.tsx`), causing `409 Conflict` (`{"current_version": 2}`) on any confirmed order, and `ReassignDialog` rendered raw JSON (`<pre>`) on 422 comparison errors.
- **Fix**: `ReassignDialog` now fetches `useGetOrderQuery(orderId, { skip: !open, refetchOnMountOrArgChange: true })` and `useGetInventoryQuery` for the line's SKU, submits the live `order.version`, displays current order/product/fulfillment details and per-warehouse on-hand/unallocated quantities, prevents selecting the current location, renders a clean comparison table instead of raw JSON, and handles `409 Conflict` by refetching the order and displaying a user-friendly message while preserving inputs.
- **Files Modified**: `frontend/src/features/orders/LineActionsDialogs.tsx`, `docs/PROGRESS.md`.
- **Verification**:
  - Frontend `vitest` (`23/23`), `eslint`, `prettier --check`, `tsc -b && vite build`: **PASSED**.
  - Backend `test_exceptions.py` (`18/18`): **PASSED**.
  - Live browser E2E & screenshots: **NOT EXECUTED**.

## Planner Actions: Final Corrections & Improvements
- **OverrideDateDialog & SplitShipmentDialog**: Both now fetch `useGetOrderQuery(orderId, { skip: !open, refetchOnMountOrArgChange: true })`, submit the live `order.version` (no hardcoded `orderVersion={1}`), handle `409 Conflict` by refetching and displaying `"This record has changed since you opened the dialog. Review the updated information before continuing."`, show shortage/shipment warnings, and `SplitShipmentDialog` renders an order-wide Shipment Breakdown table with `"Confirm and Ship"`.
- **ExplainExceptionDialog**: Added `Retry` button on error.
- **Verification**:
  - Frontend `vitest` (`23/23`), `eslint`, `prettier --check`, `tsc -b && vite build`: **PASSED**.
  - Backend `pytest` (`110/110`), `ruff`, `mypy`: **PASSED**.
  - Live browser E2E & screenshots: **NOT EXECUTED**.

## Audit Logs: Business-Friendly Presentation & Usability
- **Backend**: Added `backend/app/services/audit_enricher.py` (`enrich_audit_logs`) to batch-resolve business identifiers (`order_number`, `receipt_code`, `sku_code — name`, `code — name`) without N+1 queries, map action codes to human-readable `activity_label`, generate deterministic `summary`, and provide `related_link`. Added `actor`, `role`, and `sort` (`newest`/`oldest`) filters to `GET /api/v1/audit-logs`.
- **Frontend**: Updated `AuditLogPage.tsx` with inline expandable details directly beneath the selected row, `Changes Made` comparison table (`Field | Previous Value | Updated Value`) with `Show Unchanged Fields` toggle, collapsed `Technical Details` JSON, `[System]` badge for `seed`, and `Related Entities` links.
- **Verification**:
  - Frontend `vitest` (`23/23`), `eslint`, `prettier --check`, `tsc -b && vite build`: **PASSED**.
  - Backend `pytest` (`110/110`), `ruff`, `mypy`: **PASSED**.
  - Live browser E2E & screenshots: **NOT EXECUTED**.

## Audit Log: Professional UI Redesign
- **UI & Styling**: Added `frontend/src/pages/AuditLogPage.module.css` and redesigned `AuditLogPage.tsx` with page header/subtitle, white filter card (Entity Type & Activity Type dropdowns, Performed By, Role, Sort, Clear Filters), white table card with 2-line `Date & Time` and `Performed By` (`System Seed` + `[System]` badge), category-colored activity badges, inline expandable `Activity Overview`, `Changes Made` comparison table (`Previous Value` vs highlighted `Updated Value` with adverse red styling for cancellations), and collapsed `Technical Details` JSON.
- **Verification**:
  - Frontend `vitest` (`23/23`), `eslint`, `prettier --check`, `tsc -b && vite build`: **PASSED**.
  - Live browser E2E & screenshots: **NOT EXECUTED**.

## Final QA Remediation (BUG-001 to BUG-005)
- **BUG-001**: Unified `Ship` and `Split Shipment` on `OrderDetailPage.tsx` to open `SplitShipmentDialog` (`Confirm and Ship`, breakdown table, warning, `409` recovery).
- **BUG-002**: Added `flex-wrap: wrap` to `.nav` in `AppHeader.module.css` and `overflow-x: clip` to `body` in `global.css`.
- **BUG-003**: Added `Exception Type`, `Date Field`, `From Date`, `To Date`, and `Clear Filters` to `OrdersListPage.tsx`.
- **BUG-004 / BUG-005**: Documented overdue receipt semantics and completed business-friendly identifiers/date formatting across dialogs and Audit Log.
- **Report**: Created `docs/QA_REMEDIATION_REPORT.md`.
- **Verification**: Backend `pytest` (`110/110`), `ruff`, `mypy`: **PASSED**; Frontend `vitest` (`23/23`), `eslint`, `prettier`, `build`: **PASSED**; Browser E2E & screenshots: **NOT EXECUTED**.
