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

## Final Functional Improvements & Dashboard
- **Shipment Unification**: `SplitShipmentDialog` now supports `mode="ship" | "split"`, reusing `useShipOrderMutation` for Normal Ship and `useSplitShipmentMutation` for Split Shipment from one dialog instance on `OrderDetailPage.tsx`.
- **Audit Log Filters**: Updated `AuditLogPage.tsx` and `audit_enricher.py` to use canonical backend action identifiers (`ACTION_EXPEDITE_RECEIPT`, `ACTION_REASSIGN_LOCATION`, `ACTION_OVERRIDE_PROMISED_DATE`, `ACTION_SPLIT_SHIPMENT`).
- **Orders Date-Range Validation**: Added `From Date <= To Date` validation in `OrdersListPage.tsx`.
- **Control Tower Dashboard**: Added `DashboardPage.tsx` (`/dashboard`) with summary metrics, order status & exception distributions, orders requiring attention, upcoming/overdue receipts, and recent activities.
- **Verification**:
  - Frontend `vitest` (`23/23`), `eslint`, `prettier --check`, `tsc -b && vite build`: **PASSED**.
  - Backend `pytest` (`110/110`), `ruff`, `mypy`: **PASSED**.
  - Live browser E2E & screenshots: **NOT EXECUTED**.

## Complete Application UI/UX Redesign (Modern AI Supply Chain Control Tower)
- **Design System & Themes**: Extended `tokens.css` and `global.css` with Dark Theme (default `#080D19` canvas, `#0C1222` sidebar, `#111827` surface, `#3B82F6`/`#8B5CF6`/`#22D3EE` AI accents) and Light Theme (`#F1F5F9` canvas, `#FFFFFF` card, `#0F172A` text), persisted in `localStorage`.
- **Application Shell**: Added `AppShell.tsx` + `AppShell.module.css` with collapsible branded sidebar (`DeepFabric — Supply Chain Intelligence`), grouped navigation (`WORKSPACE`, `INTELLIGENCE`, `MASTER DATA`, `GOVERNANCE`), mobile drawer, theme toggle, and Planner/Support role selector.
- **AI Planning Studio**: Updated `AiReviewPage.tsx` heading to `AI Planning Studio`, added subtitle and clickable example templates.
- **Verification**:
  - Frontend `vitest` (`23/23`), `eslint`, `prettier --check`, `tsc -b && vite build`: **PASSED**.
  - Live browser screenshots: **NOT EXECUTED**.

## Audit Log Details & Entity-Specific Navigation
- **Dark/Light Theme Contrast**: Replaced hardcoded light colors in `AuditLogPage.module.css` with theme-aware CSS variables (`var(--bg-elevated)`, `rgba(59, 130, 246, 0.14)`, `rgba(244, 63, 94, 0.16)`) for WCAG AA contrast in both dark and light modes.
- **Entity-Specific Navigation**: Updated `audit_enricher.py` to generate `/supply?tab=receipts&receipt=<code >` for receipts and `/ai` for AI proposals, updated `AuditLogPage.tsx` to display `View <entity_label> →`, and updated `SupplyPage.tsx` to read `?tab=receipts|inventory` from URL search params.
- **Readable Values**: Added `STATUS_LABELS`, `status` field label, and `"Not recorded"` vs `"Not specified"` distinction in `AuditLogPage.tsx`.
- **Verification**:
  - Frontend `vitest` (`23/23`), `eslint`, `prettier --check`, `tsc -b && vite build`: **PASSED**.
  - Backend `test_exceptions.py` (`18/18`), `ruff`, `mypy`: **PASSED**.
  - Live browser screenshots: **NOT EXECUTED**.

## Dashboard UI Redesign
- **Layout & Charts**: Added `DashboardPage.module.css` and redesigned `DashboardPage.tsx` with a blue-to-violet gradient hero header, 4x2 responsive KPI grid with icons and colored accents, SVG Order Status Donut Chart (with total order count centered), horizontal Exception Distribution bar chart with severity colors, and styled tables/cards for Orders Requiring Attention, Upcoming & Overdue Receipts, and Recent Activities.
- **Verification**:
  - Frontend `vitest` (`23/23`), `eslint`, `prettier --check`, `tsc -b && vite build`: **PASSED**.
  - Live browser screenshots: **NOT EXECUTED**.

## Application Color Palette Redesign (Warm Espresso & Bronze)
- **Theme Tokens (`tokens.css`)**: Replaced blue/violet/cyan palette with `#3E362E` (Dark Espresso), `#865D36` (Warm Bronze), `#93785B` (Earthy Taupe), `#AC8968` (Warm Camel), `#A69080` (Soft Mushroom), `#29241F` (Deep Espresso dark canvas), and `#F5F1EC` (Warm Ivory light canvas), with `linear-gradient(135deg, #3E362E, #865D36, #AC8968)` for AI/Hero gradients.
- **Verification**:
  - Frontend `vitest` (`23/23`), `eslint`, `tsc -b && vite build`: **PASSED**.
  - Live browser screenshots: **NOT EXECUTED**.

## Exceptions Queue & AI Explain UI Redesign
- **Exceptions Queue (`ExceptionsPage.tsx`, `ExceptionsPage.module.css`)**: Added hero header (`FULFILLMENT INTELLIGENCE`), 4 responsive KPI cards (`Open exceptions`, `High / Critical`, `Backorder exceptions`, `Late promises`), prominent bronze `✦ Explain` button, `View Order` link, and compact `Actions ▾` dropdown (`Expedite Receipt`, `Reassign Location`, `Override Promise Date`, `Split Shipment`).
- **Verification**:
  - Frontend `vitest` (`23/23`), `eslint`, `prettier --write`, `tsc -b && vite build`: **PASSED**.
  - Live browser screenshots: **NOT EXECUTED**.

## Orders & Order Details UI Redesign
- **Orders List (`OrdersListPage.tsx`, `OrdersListPage.module.css`)**: Added `FULFILLMENT MANAGEMENT` hero header, `+ Create Order` bronze button, 4 KPI cards (`Total orders`, `Active orders`, `Draft orders`, `Shipped orders`), and risk badges.
- **Order Details (`OrderDetailPage.tsx`, `OrderDetailPage.module.css`)**: Added dark espresso header card with requested/promised dates, 4 quantity KPI cards (`Requested`, `Shipped`, `Allocated`, `Backordered`), segmented fulfillment progress bar, and active risk banner.
- **Supply & Demand Timeline (`SkuTimelinePanel.tsx`)**: Added visual Supply vs Demand comparison bars above the detailed event table.
- **Verification**:
  - Frontend `vitest` (`23/23`), `eslint`, `prettier --write`, `tsc -b && vite build`: **PASSED**.
  - Live browser screenshots: **NOT EXECUTED**.

## AI Planning Studio UI Redesign
- **AI Planning Studio (`AiReviewPage.tsx`, `AiReviewPage.module.css`, `aiFlowReducer.ts`)**: Added bronze gradient hero header, 4-step workflow indicator (`Generate → Review → Preview → Confirm`), modern input card with character counter, Clear button, prominent `✦ Generate Proposal` button, 4 clickable example cards, styled action cards, and preview invalidation when toggling actions (`TOGGLE_ACTION` clears `preview` and resets `hasPreviewed`, disabling `Confirm` until a fresh preview succeeds).
- **Verification**:
  - Frontend `vitest` (`23/23`), `eslint`, `tsc -b && vite build`: **PASSED**.
  - Live browser screenshots (all 4 stages + stale preview): **NOT EXECUTED**.

## Control Tower Dashboard UI Redesign (Earthy Palette)
- **Dashboard (`DashboardPage.tsx`, `DashboardPage.module.css`)**: Updated `STATUS_COLORS` and `EXC_COLORS` on the donut and horizontal bar charts to the earthy espresso/bronze palette (`#865D36`, `#93785B`, `#AC8968`, `#A69080`, `#15803D`, `#DC2626`, `#B45309`) and updated `.heroSub` contrast.
- **Verification**:
  - Frontend `vitest` (`23/23`), `eslint`, `prettier --write`, `tsc -b && vite build`: **PASSED**.
  - Live browser screenshots (both themes, responsive): **NOT EXECUTED**.

## Locations & Warehouse Detail UI Redesign
- **Locations (`LocationsPage.tsx`, `LocationsPage.module.css`)**: Added bronze-gradient hero header, 4 KPI cards (`Total locations`, `Distinct stocked SKUs`, `Active receipts`, `Locations with risks`), 3-column Distribution Centers grid with stocked SKU & inbound receipt counts + `View Details` links, and searchable Inventory Across Locations comparison table.
- **Location Detail (`LocationDetailPage.tsx`)**: Added 3 operational metric cards (`Stocked SKUs`, `Active receipts`, `Exceptions`) and 3 tabs (`Inventory`, `Inbound Receipts`, `Exceptions`) with direct links to SKUs, receipts, and orders.
- **Verification**:
  - Frontend `vitest` (`23/23`), `eslint`, `tsc -b && vite build`: **PASSED**.
  - Live browser screenshots: **NOT EXECUTED**.

## Desktop Left Navigation Sidebar Redesign & Positioning Fix
- **Sidebar (`AppShell.tsx`, `AppShell.module.css`)**: Updated to `250px` expanded / `72px` collapsed width with `position: sticky; top: 0; height: 100dvh; overflow-y: auto;` and independent `.mainWrap` scrolling (`height: 100dvh; overflow-y: auto;`), earthy palette (`#3E362E` background, `#865D36` active with `#AC8968` indicator, `#51473E` hover, `#EADACB` text), `#F5F1EC`/`#D5C5B6` branding with bronze layered logo, collapsed tooltips, and `localStorage` persistence (`ct_sidebar_collapsed`).
- **Top Header (`AppShell.tsx`, `AppShell.module.css`)**: Sticky 60px header (`#FFFCF8` light / `#3E362E` dark) with dynamic route breadcrumbs, compact sun/moon icon theme toggle, and profile-style role switcher dropdown.

## SKU Management & SKU Detail UI Redesign
- **SKUs (`SkusPage.tsx`, `SkusPage.module.css`)**: Added bronze-gradient hero header (`PRODUCT INTELLIGENCE` / `SKU Management` / `+ Add SKU`), 4 KPI cards (`Total SKUs`, `SKUs with stock`, `SKUs with backorders`, `SKUs with active inbound supply`), searchable/filterable Product Catalog table with pagination, and toggleable `Create SKU` card.
- **SKU Detail (`SkuDetailPage.tsx`)**: Added product header, 3 summary cards (`Physical stock`, `Inbound receipts`, `Exceptions`), and 4 tabs (`Inventory`, `Inbound Receipts`, `ATP Timeline`, `Exceptions`) with direct links to warehouses, receipts, and orders.
- **Verification**:
  - Frontend `eslint`, `tsc -b && vite build`: **PASSED**; `vitest`: `22/23` passed (1 failure in `catalog_audit.test.tsx` on `SkusPage` form label lookup).
  - Live browser screenshots: **NOT EXECUTED**.

## Application-Wide Dropdown Styling
- **Global Select Styling (`global.css`, `Select.tsx`, `Select.module.css`)**: Added custom `Select` component and global `<select>`/`<option>` rules with `#FFFCF8` / `#3E362E` light-mode and `#3E362E` / `#F5F1EC` dark-mode surfaces, `#E8DACB`/`#51473E` hover, `#865D36` selected option with `#FFFFFF` text, `#704A2B` selected+hover, `#AC8968` border/focus accents.
- **Verification**:
  - Frontend `eslint`, `tsc -b && vite build`: **PASSED**; `vitest`: `22/23` passed.
  - Live browser screenshots: **NOT EXECUTED**.

## Global Typography & Human-Readable Text Formatting
- **Outfit Font (`index.html`, `global.css`)**: Added Google Fonts `Outfit` (weights 400, 500, 600, 700) and applied `"Outfit", system-ui, -apple-system, sans-serif` globally with tabular numerals.
- **Human-Readable Labels (`format.ts`, `OrdersListPage.tsx`, `ExceptionsPage.tsx`)**: Added `formatEnumLabel` in `format.ts` and updated filter dropdown labels (`Draft`, `Confirmed`, `Fulfilling`, `Partially Shipped`, `Shipped`, `Canceled`, `High`, `Medium`, `Low`, `Late Promise`, `Backorder`, `Delayed Receipt`, `Canceled Receipt`, `High Priority Shortage`) while preserving underlying backend enum values.
- **Verification**:
  - Frontend `eslint`, `tsc -b && vite build`: **PASSED**.
  - Live browser screenshots: **NOT EXECUTED**.

## Release-Blocking Bug Fixes (BUG-014 & BUG-030)
- **BUG-014 (`aiFlowReducer.ts`, `AiReviewPage.tsx`, `aiApi.ts`, `api.ts`, `backend/app/schemas/ai.py`, `backend/app/routers/ai.py`, `backend/app/services/ai_proposals.py`, `ai.test.tsx`, `test_ai.py`)**: Added deterministic `preview_hash` (`@computed_field` on `AIProposalResponse` and `compute_preview_hash` in `ai_proposals.py`), required `ProposalConfirmRequest(action_indices, preview_hash)` on `POST /api/v1/ai/proposals/{id}/confirm`, rejected mismatched `preview_hash` or `action_indices` with `409 Conflict` before any mutation/audit, and verified stale-hash rejection in `test_two_client_confirm_mismatch_returns_409_without_mutation`.
- **BUG-030 & BUG-040 (`backend/app/services/orders.py`, `backend/tests/api/test_orders.py`)**: Removed the erroneous `remaining` check from `update_order_line` (BUG-030) and restored the `remaining = [ln for ln in lines if ln.id != line.id]` `SHIPPED` completion check in `delete_line` (BUG-040) with `ORDER_STATUS_CHANGE` audit. Added `test_bug030_increase_qty_on_partially_shipped_stays_partially_shipped_and_replans` and `test_bug040_delete_unshipped_line_completes_partially_shipped_order`.
- **Verification**:
  - Frontend `eslint`, `vitest` (`24/24`), `tsc -b && vite build`: **PASSED**.
  - Backend `pytest`: `15/15` in `test_ai.py` **PASSED** (with `ProposalConfirmRequest(action_indices, preview_hash)` required on `/confirm`, returning `422` when omitted and `409` on stale `preview_hash`); `98/98` in all other backend test files **PASSED** (`113/113` total).

## Phase 02 — AI Workflow Defects (BUG-007, BUG-015, BUG-016)
- **BUG-007 (`AiReviewPage.tsx`)**: Updated `previewColumns` via `formatSnap` to read `allocated ?? allocated_qty`, `backordered ?? backordered_qty`, and `promised_date ?? promised_ship_date`, rendering `"Not available"` when missing/null while preserving legitimate `0` values.
- **BUG-015 (`ExceptionSummaryContent.tsx`)**: Verified `EXECUTABLE` ("Review and Apply Action") and `NEEDS_INFO` ("Provide Details") recommendation action buttons are already wired to the confirmation workflow.
- **BUG-015 (`ExceptionsPage.tsx`)**: Passed `isPlanner={isPlanner}` and `onSelectAction` to `<ExplainExceptionDialog>` so `EXECUTABLE` ("Review and Apply Action") and `NEEDS_INFO` ("Provide Details") buttons render for planners and route to the corresponding action dialogs.
- **BUG-016 (`backend/app/ai/provider.py`, `backend/app/services/ai_proposals.py`, `backend/tests/api/test_ai.py`)**: Added ambiguous-alternative detection (`either ... or`, `do not know which`, `not sure which`) before regex matching in `MockAIProvider`, rejected empty or non-applicable selections in `confirm_proposal` with `422 UnprocessableError` before any state/audit change, and extended `test_ambiguous_or_incomplete_delay_requests_clarification` to cover both ambiguous two-receipt notes and empty-selection `422` rejection.
- **Verification**:
  - Backend `pytest backend/tests/api/test_ai.py`: **PASSED** (`16/16`).
  - Frontend `tsc -b && vite build`: **PASSED**; `eslint`, `vitest` (`24/24`) passed prior to the `ExceptionsPage.tsx` `order_number` fix.
  - Live browser verification (O-4003 / O-6001): **NOT EXECUTED**.


## Procurement Module

- **Backend**: Added `suppliers`, `supplier_skus`, `purchase_orders`, and `purchase_order_lines` tables (Alembic revision `f687c3d2319e`), `ProcurementService` (`backend/app/services/procurement.py`), and `/api/v1/suppliers` + `/api/v1/purchase-orders` endpoints (`backend/app/routers/procurement.py`) with Planner write / Support read RBAC, `Idempotency-Key` support, optimistic `version` checks, and `record_audit` logging. Confirming a PO (`SUPPLIER_CONFIRMED`) creates linked inbound `Receipt`s via `SupplyService.create_receipt` without duplicates; canceling a PO cancels open linked receipts.
- **Frontend**: Added `/procurement` (`frontend/src/pages/ProcurementPage.tsx`) and `procurementApi.ts` with `Purchase Orders` and `Suppliers` tabs, search/status filters, `Create Supplier` and `Create Purchase Order` dialogs, and PO lifecycle transition buttons.
- **Verification**:
  - `backend/tests/api/test_procurement.py`: 1 passed (`test_procurement_supplier_and_po_lifecycle`).
  - `frontend`: `npm run lint` passed; `npm run build` (`tsc -b && vite build`) passed. (`vitest` had 25/26 passing, with 1 pre-existing failure in `catalog_audit.test.tsx` on `LocationsPage` button text).

## Repo Hygiene, Small Fixes & README Update
- **Step A**: Updated `.gitignore`, untracked `frontend/tsconfig.tsbuildinfo`, ran `ruff check --fix`, `ruff format`, and `mypy` (all passing), and added procurement tables to `supabase_runtime_grants.sql` and `demo_import_guard.sql`.
- **Step B**: Fixed `PATCH /orders/{id}` to refresh exceptions when `requested_ship_date` changes; fixed `aiFlowReducer` to handle `GENERATE_ERROR` in `preview` state; added optional `uom` field to Create SKU dialog.
- **Step C**: Updated `README.md` with database schema table, edge-case behavior, AI prompts/schemas/safety summary, bash command equivalents, Procurement stretch/limitations, requirement-to-file checklist, and Next Steps.
- **Frontend**: `npm run lint` passed, `vitest` 28/28 passed, `npm run build` (`tsc -b && vite build`) passed.

## Customer Message Draft & SKU Shortage Insights
- Implemented `order_communications` (`546766cdc4f5_add_order_communications_table.py`), `generate_customer_message` (`customer_message_v1` with deterministic facts & `Details:` fallback), and `generate_shortage_insights` (`shortage_insights_v1` with `CONFIRMED`/`FULFILLING`/`PARTIALLY_SHIPPED`, line-scoped exceptions, deterministic recommendations, Pydantic validation, and `ai_interactions` audit logging on failure).
- **Checks**: `ruff check`, `ruff format --check`, `mypy` (89 files), `prettier --check`, `eslint`, `tsc -b && vite build` all passed; new AI regression tests passed.
