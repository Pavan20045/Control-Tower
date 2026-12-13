# Supply Chain Order Promising & Inventory Control Tower

A standalone web application for promising ship dates accurately, monitoring fulfillment risk, and taking corrective planner actions when supply or demand changes.

## Reviewer access

**The official assignment path is local MySQL 8.** The setup below runs without a hosted service or AI credentials using the mock provider. For a quick walkthrough, open **O-2001** to see how physical stock and receipt **R-101** contribute to its promise, then check the related exception and use Planning Studio to preview a receipt delay without confirming it.

**Optional hosted demo (synthetic data):** [Open the demo](https://deepfabric-control-tower.onrender.com) · [Backend health](https://deepfabric-control-tower-api.onrender.com/api/v1/health).

The hosted demo opens without a code for public read-only views. Open **Read-only demo** in the top bar and choose Supervisor, Planner, or Support when you need authenticated access. To switch roles, choose the new role in the same menu and enter its password; you do not need to sign out first. Only synthetic data belongs on the hosted demo. Support can view communication history and generate or copy drafts; saving a draft on the hosted demo requires Planner access. Sign-in stays active across page refreshes in a browser that accepts the secure session cookie. Sessions expire after eight hours or on sign-out. After a successful role switch, the previous session is revoked. The backend stores only a hash of the opaque cookie, allowing sessions to survive a backend restart. Cookies issued before the durable session migration require a one-time sign-in. Keep credentials out of links and public documents. If the free API is waking up, give it a moment to load. Do not confirm changes on the shared demo unless you intend to change its state.

Supabase PostgreSQL is an additional hosting option, not a replacement for the assignment's MySQL path. The [hosted deployment runbook](docs/RENDER_HOSTED_DEMO.md) covers Render, TLS, separate database roles, and guarded sample import. The development seed resets local application tables; never run it against the hosted database. Free hosting may start slowly after inactivity, and a live free-tier AI provider may throttle requests. Local mock AI remains the deterministic reviewer fallback.

## Features

**Core (Implemented)**
- **Catalog & Network**: SKUs and Locations CRUD with optimistic locking (`version`) and per-SKU lock rows (`sku_locks`).
- **Supply Modeling**: On-hand inventory balances + append-only `inventory_transactions` ledger; inbound receipts (`PLANNED`, `IN_TRANSIT`, `RECEIVED`, `CANCELED`) with idempotent `receive` and bulk creation.
- **Outbound Management**: Supply Management → Outbound shows on-hand dispatch readiness separately from shipment progress, plus filterable actual dispatch history in IST. Planners release and ship through the existing order workflows; signed-in Support reviewers can view history without changing orders.
- **Orders & Promising**: Order & line CRUD, state machine (`DRAFT -> CONFIRMED -> FULFILLING -> PARTIALLY_SHIPPED -> SHIPPED`, plus `CANCELED`), partial/split shipments, and `GET /api/v1/skus/{id}/timeline`.
- **Deterministic Allocation & ATP Engine**: Pure, I/O-free engine (`app/engine/`) computing `line_plans`, `allocations`, and time-phased ATP (`GET /api/v1/atp`).
- **Exceptions Queue & Planner Actions**: Derived exception lifecycle (`LATE_PROMISE`, `BACKORDER`, `DELAYED_RECEIPT`, `CANCELED_RECEIPT`, `HIGH_PRIORITY_SHORTAGE`) + `expedite-receipt`, `reassign-location`, `override-promised-date`, `split-shipment`, and `GET /api/v1/audit-logs`.
- **Demand Forecasting**: Planners and Supervisors can forecast daily confirmed order demand for a SKU and warehouse over 7, 14, 30, 60, or 90 days. Forecasts are advisory and use local calendar days.
- **Search, Filters, Sorting, Pagination**: DB-side `GET /api/v1/orders` with `q`, `status`, `priority`, `exception_type`, `date_field`, `date_from`/`date_to`, `sort`, `page`/`page_size`.
- **AI Capabilities**:
  - **Planner Note -> Structured Update**: The AI provider parses free-text notes into strict JSON, resolves entities against the application database, runs a rolled-back savepoint dry-run preview, and applies atomically on confirm with version & plan guards.
  - **Exception Summary**: Advisory `{what_happened, current_plan, next_best_actions}` for orders with open exceptions.
  - **Customer Communication Draft**: Generate and regenerate an order update, edit or copy the draft, or save it to order history. The app does not send messages.
  - **SKU Shortage Insights**: Review affected SKUs, uncovered quantities, and suggested next steps. Insights are advisory and do not execute operational actions.
- **Frontend**: React + TypeScript (strict) + Redux Toolkit (RTK Query) + Vite: Orders List (`/orders`), Order Detail (`/orders/:orderNumber`, with legacy numeric redirects), Supply, Dashboard, SKUs, Locations, Exceptions, AI Planning Studio, Audit Logs, and Procurement.

**Implemented stretch features:** Procurement, Customer Communication Draft, and SKU Shortage Insights are part of the hosted release.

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
Create a private `.env` at the repo root and set the values below. The database names are examples: use fresh development and test databases for an independent verification. Confirm the host and database names before migrating, seeding, or running tests. Seed and test cleanup can replace data in their selected database.
```env
DATABASE_URL=mysql+pymysql://scp_user:<password>@localhost:3306/scp_dev
TEST_DATABASE_URL=mysql+pymysql://scp_user:<password>@localhost:3306/scp_test
ENVIRONMENT=development
AI_PROVIDER=mock
AI_API_KEY=
AI_MODEL=gpt-4o-mini
AI_BASE_URL=https://api.openai.com/v1
```

For local browser sign-in, add distinct values for `DEMO_PLANNER_TOKEN`, `DEMO_SUPERVISOR_TOKEN`, and `DEMO_SUPPORT_TOKEN` to the private root `.env` for the roles you need. Use `PUBLIC_DEMO_READ_ONLY=true` only with a synthetic demo database to enable password-free reads. Open `http://localhost:5173` with the default setup; if using another frontend origin, add its exact URL to the backend's `CORS_ORIGINS` JSON list. Keep strong, distinct hosted passwords. A synthetic hosted demo can explicitly opt into shorter Planner and Supervisor passwords for browser sign-in using `ALLOW_SHORT_DEMO_PASSWORDS=true` alongside `PUBLIC_DEMO_READ_ONLY=true`. Support and direct API authentication still require strong hosted credentials. Leave the exception off for any environment with real data.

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

If 8000 or 5173 is occupied, stop only your own old instance or choose unused ports. When changing the backend port, change the Vite development proxy target to match; changing the frontend port alone does not redirect API requests.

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
2. **RTK Query -> API**: The UI exchanges the reviewer credential once for an opaque, HTTP-only session cookie and verifies its role at `/api/v1/me` before restoring access. The API also accepts Bearer authentication. The browser uses a session cookie in both local and hosted modes; local browser sign-in requires configured role passwords.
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
| `order_lines` | Order line items (`sku_id`, `requested_qty`, `shipped_qty`) |
| `allocations` | Supply-to-line allocations (`ON_HAND` or `INBOUND` receipt) |
| `line_plans` | Computed `allocated_qty`, `backordered_qty`, `promised_ship_date` per line |
| `shipments` | Recorded physical shipments per order line |
| `order_exceptions` | Open/resolved fulfillment exceptions (`BACKORDER`, `LATE_PROMISE`, etc.) |
| `audit_log` | Append-only audit trail of mutations, actors, reasons, and before/after JSON |
| `idempotency_keys` | Request deduplication store keyed by `(idempotency_key, endpoint)` |
| `ai_interactions` | Logged AI prompts, raw outputs, latency, and validation status |
| `ai_proposals` | Persisted AI action proposals, preview hashes, and confirmation status |
| `suppliers` | Supplier master records (`code`, `name`, contact details) |
| `supplier_skus` | Supplier-to-SKU procurement lead times |
| `purchase_orders` | Purchase orders (`po_number`, `supplier_id`, `status`, `version`) |
| `purchase_order_lines` | PO line items with `ordered_qty`, `expected_arrival_time`, and `receipt_id` |
| `order_communications` | Saved subject, message and communication metadata linked to an order |

Migrations use **Alembic** (`alembic upgrade head`). The schema adds procurement at `f687c3d2319e` and order communications at `546766cdc4f5`. Both revisions and their runtime grants are applied in the hosted demo. **MySQL 8** is the primary target; PostgreSQL is optional.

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

| Capability | Prompt and grounding | Persistence and safety |
|---|---|---|
| Planner note to proposed action | Requests typed JSON, resolves order/receipt/SKU references against the database, and validates supported action parameters. | Preview runs in a rolled-back savepoint. Confirm checks selected actions, entity versions, and preview hash. Generation and preview alone do not apply an action. |
| Exception summary | Uses order, supply allocation and exception context to explain the current plan and suggest next steps. | Advisory output. Any operational change requires a separate authorized planner action. |
| Customer communication draft | Uses order and line details to draft an update. Review shipment timing, location, risks, alternatives and next-update time yourself: the draft context does not consistently supply all those facts. | Generate, edit, regenerate, copy, or explicitly save to order history. No email or external message is sent. Local Support can save communications. On the shared hosted demo, Support can draft, copy and read history; only Planner can save. |
| SKU shortage insights | Computes results from active demand and current line plans. Direct stock and receipt grounding is incomplete; cross-check recommendations against the Supply screens. | Advisory only; generation does not adjust stock, orders, or receipts. |

Prompt and schema references: [AI design](docs/AI_DESIGN.md), [AI schemas](backend/app/schemas/ai.py), [proposal service](backend/app/services/ai_proposals.py), and [summary and draft services](backend/app/services/ai_summary.py). The original AI flows use a retry policy, rate limit and circuit breaker. Successful calls for the two newer features are distinguishable by prompt version in AI interactions, but do not yet have separate interaction types. Do not assume every failed provider call is logged.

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
| AI Proposals, Exception Summary, Customer Draft & Shortage Insights | `backend/app/ai/provider.py`, `backend/app/ai/resilience.py`, `backend/app/services/ai_proposals.py`, `backend/app/services/ai_summary.py`, `backend/app/routers/ai.py` |
| Seed Data | `backend/scripts/seed.py` |
| Frontend (Orders & Supply) | `frontend/src/pages/OrdersListPage.tsx`, `frontend/src/pages/OrderDetailPage.tsx`, `frontend/src/pages/SupplyPage.tsx` |
| Frontend (Exceptions, AI, Audit, Dashboard, SKUs, Locations) | `frontend/src/pages/ExceptionsPage.tsx`, `frontend/src/pages/AiReviewPage.tsx`, `frontend/src/pages/AuditLogPage.tsx`, `frontend/src/pages/DashboardPage.tsx`, `frontend/src/pages/SkusPage.tsx`, `frontend/src/pages/SkuDetailPage.tsx`, `frontend/src/pages/LocationsPage.tsx`, `frontend/src/pages/LocationDetailPage.tsx` |

---

## Tradeoffs, limitations and future scope

- **Implemented:** deterministic allocation and ATP, transaction/version guards, idempotent mutations, the two core AI flows, and local procurement and newer AI workflows as described above.
- **Known limitations:** one process owns the in-memory AI rate limiter and circuit breaker; hosted reviewer credentials are shared by role rather than individual accounts; free hosting can cold-start and the AI provider can throttle. Review generated text before using it, and do not put sensitive customer data in prompts.
- **Future scope:** lead-time-based promising, smaller page components, and broader automated browser coverage.

## Local demand-history demo

The default development seed is still the original operational dataset. The historical mode adds labelled, deterministic **synthetic** demand for forecasting. Run these commands from `backend/`, using a migrated, dedicated loopback MySQL or PostgreSQL demo database:

```bash
# Original operational dataset on a fresh migrated demo database
python -m scripts.seed --original-only

# Original dataset plus synthetic history
python -m scripts.seed --with-history --confirm-database scp_demo --days 360 --random-seed 2045
```

Replace `scp_demo` with the exact selected database name. The seed **replaces** existing application records. On a populated database, either mode requires `--confirm-database` and first writes a logical SQL backup using `mysqldump` or `pg_dump` on PATH. A failed or empty backup blocks the reset. Backups default to the ignored `.seed-backups/` folder (override with `--backup-dir`); treat them as private. Stop other application writes during backup and reseeding. Do not run this CLI on Render or Supabase.

The default archive spans the 360 completed IST calendar days before the run. Re-running on the same date with seed 2045 produces the same synthetic history. Reserved `HIST-DEMO-` orders and corresponding receipts, dispatches, and audit events are separate from the original 28 orders. Historical receipts fund historical shipments and their ledger closes to zero per SKU and warehouse, preserving the original current balances, plans, and exceptions. Archived drafts and terminal orders remain available in ordinary history and pagination; unfiltered historical totals can increase.

Forecasting labels synthetic and mixed evidence. Historical error measured on synthetic or mixed data is a demonstration, **not evidence of real-world forecast accuracy**. Some SKU and warehouse combinations deliberately remain too sparse or empty to generate a forecast.

## Sample Data
- `O-2002`: SKU-1004, 6 on-hand, promised `T`, no exception.
- `O-2001`: SKU-1004, 4 on-hand + 2 from `R-101`, promised `T+5`, `LATE_PROMISE`.
- `O-2003`: SKU-1004, 8 from `R-101`, promised `T+5`, no exception.
- `O-2004`: SKU-1004, 30 allocated, 5 backordered, `BACKORDER` + `LATE_PROMISE`.
- `O-3001` / `O-3002`: SKU-1011 tie-break (`O-3001` 3, `O-3002` 1 + 2 `BACKORDER`).
- `O-4001` / `O-4003` / `O-4002`: SKU-1007 after `R-103` cancel (`O-4001` 4 on-hand; `O-4003` 1 + 11 `BACKORDER`/`CANCELED_RECEIPT`/`HIGH_PRIORITY_SHORTAGE`/`LATE_PROMISE`; `O-4002` 0 + 4 `BACKORDER`/`CANCELED_RECEIPT`/`LATE_PROMISE`).
- `O-5001` / `O-5002`: SKU-1008 (`O-5001` 20 from delayed `R-102` at DEL, `LATE_PROMISE` + `DELAYED_RECEIPT`; `O-5002` 5 at preferred BLR).
- `O-6001`: SKU-1013, 8 on-hand + 7 from overdue `R-104`, `DELAYED_RECEIPT`.
- `O-7001`: SKU-1002, 20 allocated + 5 `BACKORDER`, manual override `T+3` resolves `LATE_PROMISE`.
- `O-8001`: SKU-1006, 15 allocated + 25 `BACKORDER`, `HIGH_PRIORITY_SHORTAGE` + `BACKORDER` + `LATE_PROMISE`.
- `O-1004` (`FULFILLING`), `O-1005` (`PARTIALLY_SHIPPED`), `O-1006` (`SHIPPED`), `O-1007` (`CANCELED`), `O-9001..9003` (`DRAFT`).

## AI Provider Setup
- Default is `AI_PROVIDER=mock` (deterministic, no key required).
- To switch to a live OpenAI-compatible provider, set `AI_PROVIDER=openai`, `AI_API_KEY`, `AI_MODEL`, and `AI_BASE_URL` in `.env`, then run `python -m scripts.ai_smoke` from `backend/`.


## Supervisor Dashboard and Warehouse Intelligence Reports

Use the same reviewer sign-in dialog. A successful Supervisor sign-in opens
`/supervisor`; the secure session restores on refresh. Supervisor inherits
Planner capabilities without changing the actor or role recorded in audit.
Only Supervisors can open the operational dashboard and generate its reports.

Set a distinct strong **`DEMO_SUPERVISOR_TOKEN`** on the hosted **backend only**
(32–512 printable ASCII characters, no whitespace). Leave it unset if the
role is not needed. Never place reviewer or provider credentials in the
repository, frontend configuration, or URL. Local auth verification can use
a production build over loopback HTTPS with isolated test credentials;
the normal development role switcher remains Planner/Support only.

| Capability | Planner | Support | Supervisor |
| --- | --- | --- | --- |
| Read operational modules and audit | Yes | Yes | Yes |
| Modify orders, inventory, inbound, outbound, procurement, or exceptions | Yes | No | Yes, inherited |
| Generate advisory AI outputs | Yes | Existing advisory access | Yes, inherited |
| Preview and confirm operational AI proposals | Yes | No | Yes, inherited |
| Use Supervisor analytics, critical issues and Warehouse Intelligence Reports | No | No | Yes |

Supervisor metrics use current inventory and persisted allocations, shipments,
ledger activity, and exception scores. Physical inventory is grouped by unit
of measure; reserved stock is capped by actual on-hand stock. Unassigned
demand is reported separately. Issue ranking is risk descending, then priority,
requested date, and first detection. Date filters use IST and scope dated
orders, exceptions, receipts, and historical events, not a reconstructed
inventory snapshot.

**Fifth AI capability:** Warehouse Intelligence Reports compile a verified current
snapshot and actual events for a chosen warehouse scope and daily, weekly, monthly,
or custom period. The report distinguishes verified operational facts from advisory
interpretation; it marks deterministic fallback when live generation is unavailable.
Investigation links open the same Orders, Exceptions, Inbound and Location views;
corrective actions still require the existing confirmation flow. Reports can be
copied, regenerated, or printed to PDF using the browser’s Save as PDF option.

### Gemini credentials and failover

For Gemini's OpenAI-compatible API, use `AI_PROVIDER=openai`, the configured
`AI_BASE_URL` and `AI_MODEL`, and `AI_API_KEY` for the primary credential.
Set `AI_SECONDARY_API_KEY` optionally on the backend. Both credentials call the
same endpoint and model. Keep local values in an ignored root `.env` and hosted
values in the Render **API Web Service** environment, never in a `VITE_` variable.

The shared provider prefers the primary credential, can use the secondary for
eligible credential or transient service failures, and resumes the primary after
recovery. Gemini [rate limits apply per project, not per key](https://ai.google.dev/gemini-api/docs/rate-limits).
A quota response or explicit provider backoff is respected across both credentials;
the standby is not extra quota. If no credential can serve the request, the
feature uses its deterministic path. Mock mode sends no provider requests.
The shared behavior applies to Planner Note, Exception Summary, Customer Message
Draft, Shortage Insights and Warehouse Intelligence Reports. Future AI features
should use the same provider. Demand Forecasting itself remains statistical.

Supervisor report audit records are append-only and separate from the Planner AI
interaction history. Apply the additive Alembic
revision `933ef174b035` and the PostgreSQL runtime grants before enabling reports
on an existing hosted database. Rolling back application code does not require
dropping the private audit table or rewriting historical records.

Permanent cross-module implementation requirements are in [AGENTS.md](AGENTS.md).

## Demand forecasting

In **Forecasting** (`/forecasting`), select a SKU, warehouse, and horizon, then choose **Generate Forecast**. **Refresh** recalculates the same selection using current data. Planner and Supervisor can open the page and call `GET /api/v1/forecasting/demand`; the backend enforces the same permissions as the sidebar and route.

Demand is booked once from confirmed order lines, not inferred from shipments or derived allocation plans. A line's recorded warehouse preference takes precedence over an order's; demand with no explicit warehouse is not assigned to one. A partially fulfilled order's shipped units are part of its original demand, not an additional demand stream. Drafts and canceled unfulfilled quantities do not count. The historical chart covers complete warehouse-local days and does not infer records before the first eligible demand. Historical quantities and warehouse attribution use current order records, so later edits can revise the retrospective series.

The backend compares statistical methods chronologically when the history supports a useful comparison. Reliability is based on historical forecast error, not an AI confidence score or a guarantee of future demand. When observations are too sparse or insufficient, the page explains the limitation instead of creating quantities or filling in fictitious history. Forecasts never update allocation, ATP, stock, receipts, or purchasing. No inventory forecast or replenishment recommendation is generated.

## Procurement Module — Stretch (beyond the brief)

- **Suppliers & Lead Times**: `/api/v1/suppliers` manages supplier profiles and SKU-specific procurement lead times (`supplier_skus`).
- **Purchase Orders**: Create and approve single- or multi-line POs, then record supplier-confirmed quantities and dates. Confirmation generates linked inbound receipts. Use version and idempotency keys for mutations.
- **Receiving and cancellation**: Receive part of a linked receipt through Supply Management or finish the remaining quantity. Receipt totals, stock, the ledger, PO progress, and audit records are updated together. Cancel only unreceived quantities, with a reason. See [Procurement receiving and repair](docs/PROCUREMENT_RECEIVING.md) for compatibility and the local-only reconciliation procedure.

### Customer Message Draft & SKU Shortage Insights
- **Customer Message Draft** (`POST /api/v1/ai/orders/{id}/customer-message`, `prompt_version="customer_message_v1"`): Builds deterministic order facts (line SKU, requested/allocated/backordered, planned location, allocation sources, promised date, open exceptions, risk sentences, options, and next update date). The provider selects tone only; the backend formats shipment claims from recorded facts. Planner and Supervisor can save approved messages in hosted mode; Support saves are allowed only in local development.
- **SKU Shortage Insights** (`POST /api/v1/ai/shortage-insights`, `prompt_version="shortage_insights_v1"`): Aggregates deterministic backordered demand (`CONFIRMED`, `FULFILLING`, `PARTIALLY_SHIPPED`), line-scoped exceptions, on-hand balances, and open receipts (`PLANNED`, `IN_TRANSIT`) with deterministic recommendations (pull forward, rebalance, reprioritize). AI is used only to reword recommendations, validated by Pydantic, falling back to deterministic text on failure while still logging to `ai_interactions` under feature `EXCEPTION_SUMMARY`.

### Business time and warehouse locations

The demo ships from Mumbai (BOM), Delhi (DEL), and Bengaluru (BLR). The default business timezone is `Asia/Kolkata`; the browser displays timestamp instants in IST. Fulfillment days use the relevant warehouse timezone, and an order-level date without a warehouse uses IST. Requested and promised ship dates are calendar dates and are not timezone-converted. Timestamp instants (including receipt and purchase-order ETAs) are stored in UTC. API integrations should send an explicit offset; legacy offset-less API values are interpreted as UTC. The location migration updates the three known warehouse records in place without shifting historical dates or timestamps. Existing local MySQL snapshots that previously used a non-UTC server timezone may already contain a mix of local wall-clock values and UTC; those historical values are not automatically reinterpreted or rewritten.
