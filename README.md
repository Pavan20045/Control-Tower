# Supply Chain Order Promising & Inventory Control Tower

A standalone web application for promising ship dates accurately, monitoring fulfillment risk, and taking corrective planner actions when supply or demand changes.

## Reviewer access

**The official assignment path is local MySQL 8.** The setup below runs without a hosted service or AI credentials using the mock provider. For a quick walkthrough, open **O-2001** to see how physical stock and receipt **R-101** contribute to its promise, then check the related exception and use Planning Studio to preview a receipt delay without confirming it.

**Optional hosted demo (synthetic data):** [Open the reviewer app](https://deepfabric-control-tower.onrender.com) · [Backend health](https://deepfabric-control-tower-api.onrender.com/api/v1/health) · [Deployment branch](https://github.com/Pavan20045/Control-Tower/tree/deployment/supabase).

1. Open the reviewer app and enter the credential provided separately by the submitter. Do not put it in a URL, issue, or public comment.
2. Use **Planner** for Planning Studio and authorized planner actions, or **Support** for read-only review of operational data. The server assigns the role; it cannot be switched in the hosted UI. Refresh or sign out to clear the session.
3. On the hosted demo, preview actions without confirming them to keep the shared sample scenario unchanged. If the backend is waking up, wait for the health link to report ready, then retry sign-in. Use local MySQL and mock AI if the free services are unavailable or rate-limited.

Supabase PostgreSQL is an additional hosting option, not a replacement for the assignment's MySQL path. The [hosted deployment runbook](docs/RENDER_HOSTED_DEMO.md) covers Render, TLS, separate database roles, and guarded sample import. The development seed resets local application tables; never run it against the hosted database. Free hosting may start slowly after inactivity, and a live free-tier AI provider may throttle requests. Local mock AI remains the deterministic reviewer fallback.

## Features

**Core (Implemented)**
- **Catalog & Network**: SKUs and Locations CRUD with optimistic locking (`version`) and per-SKU lock rows (`sku_locks`).
- **Supply Modeling**: On-hand inventory balances + append-only `inventory_transactions` ledger; inbound receipts (`PLANNED`, `IN_TRANSIT`, `RECEIVED`, `CANCELED`) with idempotent `receive` and bulk creation.
- **Orders & Promising**: Order & line CRUD, state machine (`DRAFT -> CONFIRMED -> FULFILLING -> PARTIALLY_SHIPPED -> SHIPPED`, plus `CANCELED`), partial/split shipments, and `GET /api/v1/skus/{id}/timeline`.
- **Deterministic Allocation & ATP Engine**: Pure, I/O-free engine (`app/engine/`) computing `line_plans`, `allocations`, and time-phased ATP (`GET /api/v1/atp`).
- **Exceptions Queue & Planner Actions**: Derived exception lifecycle (`LATE_PROMISE`, `BACKORDER`, `DELAYED_RECEIPT`, `CANCELED_RECEIPT`, `HIGH_PRIORITY_SHORTAGE`) + `expedite-receipt`, `reassign-location`, `override-promised-date`, `split-shipment`, and `GET /api/v1/audit-logs`.
- **Search, Filters, Sorting, Pagination**: DB-side `GET /api/v1/orders` with `q`, `status`, `priority`, `exception_type`, `date_field`, `date_from`/`date_to`, `sort`, `page`/`page_size`.
- **AI Capabilities**:
  - **Planner Note -> Structured Update**: The AI provider parses free-text notes into strict JSON, resolves entities against the application database, runs a rolled-back savepoint dry-run preview, and applies atomically on confirm with version & plan guards.
  - **Exception Summary**: Advisory `{what_happened, current_plan, next_best_actions}` for orders with open exceptions.
- **Frontend**: React + TypeScript (strict) + Redux Toolkit (RTK Query) + Vite: Orders List (`/orders`), Order Detail (`/orders/:id`), Supply, Dashboard, SKUs, Locations, Exceptions, AI Planning Studio, and Audit Logs.

**Not Implemented / Stretch**
- AI Customer Communication Draft (stretch) and AI SKU Shortage Insights (optional).

---

## Tech Stack & Dependencies

- **Frontend**: React 18, TypeScript (strict), Redux Toolkit + RTK Query (server state & cache invalidation), React Router (lazy routes), Vite, `@fontsource/source-sans-3` (self-hosted font), Vitest + Testing Library, ESLint + Prettier.
- **Backend**: FastAPI (REST `/api/v1`), Pydantic + pydantic-settings (validation & env config), SQLAlchemy 2.0 with PyMySQL and optional PostgreSQL via Psycopg 3, Alembic (schema migrations), HTTPX (OpenAI-compatible AI HTTP calls & test client), pytest + ruff + mypy.
- **Database**: MySQL 8.x (with `READ COMMITTED` isolation and `SELECT ... FOR UPDATE` on `sku_locks`).
- **In-Process Substitutions**: Rate limiting (token bucket) and circuit breaking are implemented in-process rather than adding Redis/Celery, keeping deployment single-process.

---

## Setup & Run

### Prerequisites
- Python 3.10+, Node.js 22 LTS, MySQL 8.x running on `localhost:3306`.

### 1. Create MySQL Databases & User
```sql
CREATE DATABASE IF NOT EXISTS scp_dev CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
CREATE DATABASE IF NOT EXISTS scp_test CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
CREATE USER IF NOT EXISTS 'scp_user'@'localhost' IDENTIFIED BY '<password>';
GRANT ALL PRIVILEGES ON scp_dev.* TO 'scp_user'@'localhost';
GRANT ALL PRIVILEGES ON scp_test.* TO 'scp_user'@'localhost';
FLUSH PRIVILEGES;
```

### 2. Environment Variables
Create a private `.env` at the repo root and set:
```env
DATABASE_URL=mysql+pymysql://scp_user:<password>@localhost:3306/scp_dev
TEST_DATABASE_URL=mysql+pymysql://scp_user:<password>@localhost:3306/scp_test
ENVIRONMENT=development
AI_PROVIDER=mock
AI_API_KEY=
AI_MODEL=gpt-4o-mini
AI_BASE_URL=https://api.openai.com/v1
```

### 3. Backend Setup, Migrations & Seed
```powershell
python -m venv backend\.venv
backend\.venv\Scripts\pip install -e "backend[dev]"
Push-Location backend; .\.venv\Scripts\alembic upgrade head; Pop-Location
Push-Location backend; .\.venv\Scripts\python -m scripts.seed; Pop-Location
```
```bash
python -m venv backend/.venv
backend/.venv/bin/pip install -e "backend[dev]"
(cd backend && ./.venv/bin/alembic upgrade head)
(cd backend && ./.venv/bin/python -m scripts.seed)
```

### 4. Run Backend & Frontend
```powershell
# Terminal 1 (Backend on :8000)
backend\.venv\Scripts\uvicorn app.main:app --app-dir backend --reload --port 8000

# Terminal 2 (Frontend on :5173, proxies /api -> :8000)
cd frontend
npm ci
npm run dev
```
```bash
# Terminal 1 (Backend on :8000)
backend/.venv/bin/uvicorn app.main:app --app-dir backend --reload --port 8000

# Terminal 2 (Frontend on :5173, proxies /api -> :8000)
cd frontend && npm ci && npm run dev
```

### 5. Run All Checks & Tests
```powershell
# Backend
backend\.venv\Scripts\ruff check backend\app backend\tests backend\scripts
backend\.venv\Scripts\ruff format --check backend\app backend\tests backend\scripts
backend\.venv\Scripts\mypy backend\app backend\tests backend\scripts --config-file backend\pyproject.toml
$env:TEST_DATABASE_URL="mysql+pymysql://scp_user:<password>@localhost:3306/scp_test"
backend\.venv\Scripts\pytest backend\tests

# Frontend
cd frontend
npm run lint
npm run format:check
npm test
npm run build
```
```bash
# Backend
backend/.venv/bin/ruff check backend/app backend/tests backend/scripts
backend/.venv/bin/ruff format --check backend/app backend/tests backend/scripts
backend/.venv/bin/mypy backend/app backend/tests backend/scripts --config-file backend/pyproject.toml
TEST_DATABASE_URL="mysql+pymysql://scp_user:<password>@localhost:3306/scp_test" backend/.venv/bin/pytest backend/tests

# Frontend
cd frontend && npm run lint && npm run format:check && npm test && npm run build
```

---

## Architecture & Request Flow

1. **UI -> Redux**: User submits a form; `useIdempotentKey` attaches a UUID `Idempotency-Key` header.
2. **RTK Query -> API**: `fetchBaseQuery` sends `Authorization: Bearer <credential>` to `/api/v1/...`.
3. **Validation**: FastAPI + Pydantic validate input; `require_planner` enforces RBAC.
4. **Transaction & Lock**: Service acquires `SELECT ... FOR UPDATE` on `sku_locks` in ascending `sku_id` order (`READ COMMITTED` isolation), checks `version` (`409` if stale), mutates state, and writes `audit_log`.
5. **Engine**: `recompute_skus` runs the pure `app/engine/allocation.py`, atomically replaces `line_plans` and `allocations` for the locked SKUs, and refreshes `order_exceptions`.
6. **Response -> UI**: `run_idempotent` stores the response in `idempotency_keys` and commits once. RTK Query invalidates affected tags (`orders`, `order`, `inventory`, `receipts`, `exceptions`, `atp`, `timeline`, `audit`).

---

## Database schema & migrations

| Table | Purpose |
|---|---|
| `skus` | Product catalog (`sku_code`, `name`, `uom`, `lead_time_days`) |
| `sku_locks` | Per-SKU lock rows for `SELECT ... FOR UPDATE` serialization |
| `locations` | Warehouse/DC master (`code`, `name`, `timezone`) |
| `inventory_balances` | Current `on_hand_qty` per `(sku_id, location_id)` |
| `inventory_transactions` | Immutable inventory adjustment and shipment ledger |
| `receipts` | Inbound supply (`receipt_code`, `quantity`, `expected_arrival_time`, `status`) |
| `receipt_events` | Receipt lifecycle and ETA change history |
| `orders` | Sales orders (`order_number`, `priority`, `status`, `requested_ship_date`) |
| `order_lines` | Order line items (`sku_id`, `ordered_qty`, `shipped_qty`) |
| `allocations` | Supply-to-line allocations (`ON_HAND` or `INBOUND` receipt) |
| `line_plans` | Computed `allocated_qty`, `backordered_qty`, `promised_ship_date` per line |
| `shipments` | Recorded physical shipments per order line |
| `order_exceptions` | Open/resolved fulfillment exceptions (`BACKORDER`, `LATE_PROMISE`, etc.) |
| `audit_log` | Append-only audit trail of mutations, actors, reasons, and before/after JSON |
| `idempotency_keys` | Request deduplication store keyed by `(actor, endpoint, key)` |
| `ai_interactions` | Logged AI prompts, raw outputs, latency, and validation status |
| `ai_proposals` | Persisted AI action proposals, preview hashes, and confirmation status |
| `suppliers` | Supplier master records (`code`, `name`, contact details) |
| `supplier_skus` | Supplier-to-SKU procurement lead times |
| `purchase_orders` | Purchase orders (`po_number`, `supplier_id`, `status`, `version`) |
| `purchase_order_lines` | PO line items with `ordered_qty`, `expected_arrival_time`, and `receipt_id` |

Migrations use **Alembic** with one revision per phase (`alembic upgrade head`). **MySQL 8** is the primary target; **PostgreSQL** is optional.

---

## Allocation, ATP & Edge Cases
- **Tie-breaker**: `is_draft` asc -> `priority` (`HIGH > MED > LOW`) -> `confirmed_at` asc -> `order_number` asc -> `line_id` asc.
- **Supply order**: `ON_HAND` (`today`) -> `PLANNED`/`IN_TRANSIT` receipts by `(max(eta, today), receipt_code)`. `RECEIVED` and `CANCELED` receipts are excluded.
- **Idempotent receive**: `POST /receipts/{id}/receive` checks `status == RECEIVED` after locking and returns `200` before version checks.
- **Concurrency**: `sku_locks` + `READ COMMITTED` + `version` optimistic locking serialize competing confirms, adjustments, and receives.

### Edge-case behavior
- **Last units of on-hand**: Competing confirmed orders are sorted deterministically by priority (`HIGH > MED > LOW`), then `confirmed_at`, `order_number`, and `line_id`; the higher-ranked order claims the remaining on-hand units while lower-ranked orders fall back to inbound receipts or backorder.
- **Receipt edit or delay after allocations exist**: Updating a receipt's quantity or `expected_arrival_time` recomputes all affected SKUs, updating `promised_ship_date` and opening `DELAYED_RECEIPT` or `LATE_PROMISE` exceptions when `original_eta < current_eta`.
- **Canceled receipt that was already used**: Canceling a `PLANNED` or `IN_TRANSIT` receipt removes its supply, recomputes affected orders (moving lines to other supply or backorder), and opens a `CANCELED_RECEIPT` exception.
- **Partial allocation completed when inbound arrives**: When a new receipt is created or received into on-hand, `recompute_skus` re-allocates open demand so previously backordered or partially allocated lines are filled and their `BACKORDER` exceptions resolve.
- **Order edits after confirmation**: Editing quantities, lines, `priority`, `preferred_location_id`, or `requested_ship_date` on a confirmed/partially shipped order increments `version` and recomputes allocations, promised dates, and exceptions in the same transaction.
- **Order cancel releasing supply**: Canceling an order removes its allocations and recomputes the affected SKUs so freed on-hand or inbound supply is immediately re-allocated to other open orders.
- **Rapid edits and re-running allocation**: `sku_locks` (`SELECT ... FOR UPDATE`) combined with optimistic `version` checks serialize concurrent mutations per SKU, and `recompute_skus` is idempotent so re-running allocation produces identical plans.

---

## AI Features & Safety
- **Prompts & Schemas**: Documented in [docs/AI_DESIGN.md](docs/AI_DESIGN.md). Two system prompts are used: (1) the planner-note proposal prompt, which outputs `{"actions": [...]}` with typed action objects (`DELAY_RECEIPT`, `EXPEDITE_RECEIPT`, `REASSIGN_LOCATION`, `OVERRIDE_PROMISE`, `SPLIT_SHIPMENT`), and (2) the exception-summary prompt, which outputs `{"what_happened", "current_plan", "next_best_actions", "recommended_actions"}`.
- **Safety**: Dry-run preview runs in a rolled-back savepoint (`db.begin_nested()`) and returns a `preview_hash`; confirmation validates `entity_versions`, `action_indices`, and `preview_hash` (`409` on mismatch or drift) before executing any mutation.
- **Resilience & Audit**: 3 retries (`0.5s, 1s, 2s` + jitter), 5-failure/30s circuit breaker (`503`), per-user token bucket (`429` + `Retry-After`). Every AI call is logged in `ai_interactions` and every proposal lifecycle in `ai_proposals`.

---

## Requirement-to-File Checklist

| Requirement | Implementation |
|---|---|
| Catalog (`skus`, `locations`, `sku_locks`) | `backend/app/models/catalog.py`, `backend/app/routers/skus.py`, `backend/app/routers/locations.py` |
| Supply (`inventory_balances`, `inventory_transactions`, `receipts`, `receipt_events`) | `backend/app/models/supply.py`, `backend/app/services/inventory.py`, `backend/app/services/supply.py`, `backend/app/routers/supply.py` |
| Pure Allocation & ATP Engine | `backend/app/engine/allocation.py`, `backend/app/engine/atp.py`, `backend/app/engine/reasons.py` |
| Orders, State Machine, Recompute | `backend/app/models/orders.py`, `backend/app/services/order_state.py`, `backend/app/services/orders.py`, `backend/app/services/planning.py` |
| Exceptions, Planner Actions, Audit Log | `backend/app/models/exceptions.py`, `backend/app/services/exceptions.py`, `backend/app/services/actions.py`, `backend/app/routers/exceptions.py` |
| Order Search, Filters, Sort, Pagination | `backend/app/repositories/order_search.py`, `backend/app/routers/orders.py` |
| AI Proposals & Exception Summary | `backend/app/ai/provider.py`, `backend/app/ai/resilience.py`, `backend/app/services/ai_proposals.py`, `backend/app/services/ai_summary.py`, `backend/app/routers/ai.py` |
| Seed Data | `backend/scripts/seed.py` |
| Frontend (Orders & Supply) | `frontend/src/pages/OrdersListPage.tsx`, `frontend/src/pages/OrderDetailPage.tsx`, `frontend/src/pages/SupplyPage.tsx` |
| Frontend (Exceptions, AI, Audit, Dashboard, SKUs, Locations) | `frontend/src/pages/ExceptionsPage.tsx`, `frontend/src/pages/AiReviewPage.tsx`, `frontend/src/pages/AuditLogPage.tsx`, `frontend/src/pages/DashboardPage.tsx`, `frontend/src/pages/SkusPage.tsx`, `frontend/src/pages/SkuDetailPage.tsx`, `frontend/src/pages/LocationsPage.tsx`, `frontend/src/pages/LocationDetailPage.tsx` |

---

## Tradeoffs & Next Steps
- **Tradeoffs**: In-process rate limiter/breaker and stub bearer auth keep the stack minimal; `sku_locks` serializes per-SKU writes cleanly at moderate throughput.
- **Next Steps**: add AI customer message drafts and SKU shortage insights; per-line procurement confirmation; split large page components; partial receiving; lead-time-based promising; browser end-to-end tests.

## Sample Data
- `O-2002`: SKU-1004, 6 on-hand, promised `T`, no exception.
- `O-2001`: SKU-1004, 4 on-hand + 2 from `R-101`, promised `T+5`, `LATE_PROMISE`.
- `O-2003`: SKU-1004, 8 from `R-101`, promised `T+5`, no exception.
- `O-2004`: SKU-1004, 30 allocated, 5 backordered, `BACKORDER` + `LATE_PROMISE`.
- `O-3001` / `O-3002`: SKU-1011 tie-break (`O-3001` 3, `O-3002` 1 + 2 `BACKORDER`).
- `O-4001` / `O-4003` / `O-4002`: SKU-1007 after `R-103` cancel (`O-4001` 4 on-hand; `O-4003` 1 + 11 `BACKORDER`/`CANCELED_RECEIPT`/`HIGH_PRIORITY_SHORTAGE`/`LATE_PROMISE`; `O-4002` 0 + 4 `BACKORDER`/`CANCELED_RECEIPT`/`LATE_PROMISE`).
- `O-5001` / `O-5002`: SKU-1008 (`O-5001` 20 from delayed `R-102` at TX, `LATE_PROMISE` + `DELAYED_RECEIPT`; `O-5002` 5 at preferred CA).
- `O-6001`: SKU-1013, 8 on-hand + 7 from overdue `R-104`, `DELAYED_RECEIPT`.
- `O-7001`: SKU-1002, 20 allocated + 5 `BACKORDER`, manual override `T+3` resolves `LATE_PROMISE`.
- `O-8001`: SKU-1006, 15 allocated + 25 `BACKORDER`, `HIGH_PRIORITY_SHORTAGE` + `BACKORDER` + `LATE_PROMISE`.
- `O-1004` (`FULFILLING`), `O-1005` (`PARTIALLY_SHIPPED`), `O-1006` (`SHIPPED`), `O-1007` (`CANCELED`), `O-9001..9003` (`DRAFT`).

## AI Provider Setup
- Default is `AI_PROVIDER=mock` (deterministic, no key required).
- To switch to a live OpenAI-compatible provider, set `AI_PROVIDER=openai`, `AI_API_KEY`, `AI_MODEL`, and `AI_BASE_URL` in `.env`, then run `python -m scripts.ai_smoke` from `backend/`.


## Procurement Module — Stretch (beyond the brief)

- **Suppliers & Lead Times**: `/api/v1/suppliers` manages supplier profiles and SKU-specific procurement lead times (`supplier_skus`).
- **Purchase Orders**: `/api/v1/purchase-orders` supports POs (`DRAFT -> APPROVED -> SUPPLIER_CONFIRMED -> CANCELED`) with optimistic concurrency (`version`) and `Idempotency-Key` protection. Confirming a PO automatically generates linked inbound `Receipt`s via `SupplyService.create_receipt`.
- **UI**: Accessible from the **Procurement** sidebar entry (`/procurement`) with `Purchase Orders` and `Suppliers` tabs.
- **Known Limitations**: Receiving a receipt does not update the purchase order status; confirmation applies one quantity and date to all lines; and the UI creates single-line purchase orders.
