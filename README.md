# 1. Problem Statement

**DeepFabric — Supply Chain Order Promising & Inventory Control Tower**

A customer asks, “Can you ship six monitors by Friday?” The answer depends on more than the total stock in a spreadsheet. The six units may be split across warehouses, some may already be allocated to higher-priority orders, and the next inbound receipt may be late or canceled. A warehouse can have enough stock on paper while being unable to dispatch the order in full today. Without a shared view, sales overpromise, planners spend time reconciling shortages by hand, and customers receive updates that omit units already shipped.

DeepFabric brings order demand, warehouse stock, inbound receipts, supplier purchase orders, allocations, shipments, exceptions, and their audit trail into one application. The backend calculates which eligible supply each competing order may use and when it can ship. It distinguishes stock on hand from incoming units, dispatchable quantities from allocations, and computed promises from manual overrides. When supply or demand changes, the plan is recalculated and risks become visible to the people who can act. Procurement shows what suppliers confirmed, what the warehouse actually received, and what still remains. It does not automatically order new stock.

It is a **Control Tower** because the same operational event is visible from multiple perspectives: a delayed receipt can change an order promise, open an exception, alter dispatch readiness, and appear on the Supervisor Dashboard. Operators can move from the indicator to the order, warehouse, receipt, or evidence and see who changed it and why.

- **Deterministic planning** owns allocations, available-to-promise (ATP), promise dates, risk scoring and operational writes.
- **AI-POWERED assistance** interprets a planner's note, summarizes exceptions, drafts customer updates, suggests shortage mitigations, and prepares Supervisor briefings. It does not change an order from a generated suggestion without the application’s explicit confirmation flow.
- **Statistical demand forecasting** projects quantity from booked demand by stock-keeping unit (SKU) and warehouse. It is not generative AI and does not yet predict inventory depletion or issue replenishment orders.

> **Version scope.** This guide describes the reviewed integrated application at `6799859`, including the verified Procurement receiving and durable-session fixes. This README-only update does not publish that application code. The default GitHub checkout and the hosted demo still run earlier application revisions, so some screens and API fields described here will not be available there yet. When cloning an earlier commit, follow that commit’s migration and feature state. See [Deployment](#18-deployment) for the published and hosted versions.

<details>
<summary><strong>Table of contents</strong></summary>

- [1. Problem Statement](#1-problem-statement)
- [2. Project Setup and Installation](#2-project-setup-and-installation)
- [3. Application Features](#3-application-features)
  - [3.1 Authentication and Role Management](#31-authentication-and-role-management)
  - [3.2 Main Dashboard](#32-main-dashboard)
  - [3.3 SKU Management](#33-sku-management)
  - [3.4 Location Management](#34-location-management)
  - [3.5 Inventory Management](#35-inventory-management)
  - [3.6 Inbound Receipt Management](#36-inbound-receipt-management)
  - [3.7 Order Management](#37-order-management)
  - [3.8 Allocation Engine](#38-allocation-engine)
  - [3.9 Available-to-Promise (ATP)](#39-available-to-promise-atp)
  - [3.10 Order Promising](#310-order-promising)
  - [3.11 Fulfillment Timeline](#311-fulfillment-timeline)
  - [3.12 Exceptions Queue and Risk Scoring](#312-exceptions-queue-and-risk-scoring)
  - [3.13 Planner Actions](#313-planner-actions)
  - [3.14 Outbound Management](#314-outbound-management)
  - [3.15 Supplier Management](#315-supplier-management)
  - [3.16 Procurement and Purchase Orders](#316-procurement-and-purchase-orders)
  - [3.17 Supervisor Dashboard](#317-supervisor-dashboard)
- [4. AI-Powered Features](#4-ai-powered-features)
  - [4.1 AI Planner Note: AI-POWERED](#41-ai-planner-note-ai-powered)
  - [4.2 AI Exception Summary: AI-POWERED](#42-ai-exception-summary-ai-powered)
  - [4.3 AI Customer Communication Draft: AI-POWERED](#43-ai-customer-communication-draft-ai-powered)
  - [4.4 AI SKU Shortage Insights: AI-POWERED](#44-ai-sku-shortage-insights-ai-powered)
  - [4.5 AI Warehouse Intelligence Report: AI-POWERED](#45-ai-warehouse-intelligence-report-ai-powered)
  - [4.7 AI Provider Architecture and Resilience](#47-ai-provider-architecture-and-resilience)
- [5. Forecasting and Predictive Analytics](#5-forecasting-and-predictive-analytics)
  - [5.1 Demand Forecasting](#51-demand-forecasting)
  - [5.2 Inventory Forecasting: future scope](#52-inventory-forecasting-future-scope)
  - [5.3 Predictive Stockout Detection: future scope](#53-predictive-stockout-detection-future-scope)
  - [5.4 Intelligent Replenishment Recommendations: future scope](#54-intelligent-replenishment-recommendations-future-scope)
- [6. Search, Filters and Navigation](#6-search-filters-and-navigation)
- [7. Audit Logging and Traceability](#7-audit-logging-and-traceability)
- [8. Complete System Architecture](#8-complete-system-architecture)
- [9. Technology Stack](#9-technology-stack)
- [10. Database Design](#10-database-design)
- [11. API Architecture and Documentation](#11-api-architecture-and-documentation)
- [12. Business Rules and Mathematical Logic](#12-business-rules-and-mathematical-logic)
- [13. Concurrency, Determinism and Data Integrity](#13-concurrency-determinism-and-data-integrity)
- [14. Cross-Module Integration](#14-cross-module-integration)
- [15. Sample Dataset and Demonstration Scenarios](#15-sample-dataset-and-demonstration-scenarios)
- [16. Security and AI Safety](#16-security-and-ai-safety)
- [17. Testing and Quality Assurance](#17-testing-and-quality-assurance)
- [18. Deployment](#18-deployment)
- [19. Engineering Decisions and Tradeoffs](#19-engineering-decisions-and-tradeoffs)
- [20. Future Scope and Known Limitations](#20-future-scope-and-known-limitations)

</details>

## 2. Project Setup and Installation

## Prerequisites

| Requirement | Version or choice |
|---|---|
| Git | A current Git installation available on your terminal path |
| Python | 3.10 or newer; Python 3.12 is a suitable development choice |
| Node.js and npm | Node.js 22 LTS or a newer supported Node release; use the bundled npm and the checked-in npm lock |
| Database | MySQL 8.x is the primary local path. PostgreSQL is also supported via Psycopg; Supabase is a hosted PostgreSQL option |
| Browser | Current Chromium, Chrome, or another browser supporting the session-cookie and print features used by the application |
| Optional | `mysqldump` or `pg_dump` on your terminal path for backed-up reseeding of a populated local database |

Use a **new local development database** and a **separate disposable test database**. Do not point the test runner or seed command at a shared or hosted database.

### 2.1 Clone and install dependencies

```bash
git clone https://github.com/Pavan20045/Control-Tower.git
cd Control-Tower
python -m venv .venv
```

Activate the environment in your shell:

```powershell
# Windows PowerShell
.\.venv\Scripts\Activate.ps1
```

```bash
# macOS, Linux, or WSL
source .venv/bin/activate
```

If PowerShell disallows activation, use the virtual environment’s Python directly (`.\.venv\Scripts\python.exe -m pip ...`), or use Command Prompt activation (`.venv\Scripts\activate.bat`). Do not relax a machine-wide security policy just to activate the project.

```bash
python -m pip install -e "backend[dev]"
cd frontend
npm ci
cd ..
```

### 2.2 Create local MySQL databases

From the MySQL interactive client as your **local** administrator, run the following after replacing the password placeholder. Use a separate account and do not connect as database root from the application.

```sql
CREATE DATABASE scp_dev CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
CREATE DATABASE scp_test CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
CREATE USER 'scp_user'@'localhost' IDENTIFIED BY '<choose-your-own-local-password>';
GRANT ALL PRIVILEGES ON scp_dev.* TO 'scp_user'@'localhost';
GRANT ALL PRIVILEGES ON scp_test.* TO 'scp_user'@'localhost';
```

Set the application’s environment in a private `.env` at the repository root. The following uses a **placeholder**, not an actual connection string; replace it with your own URL-encoded password before starting.

```dotenv
DATABASE_URL=mysql+pymysql://scp_user:<encoded-local-password>@localhost:3306/scp_dev
TEST_DATABASE_URL=mysql+pymysql://scp_user:<encoded-local-password>@localhost:3306/scp_test
ENVIRONMENT=development
PUBLIC_DEMO_READ_ONLY=true
ALLOW_SHORT_DEMO_PASSWORDS=false
DEMO_PLANNER_TOKEN=<choose-a-distinct-local-planner-password>
DEMO_SUPERVISOR_TOKEN=<choose-a-distinct-local-supervisor-password>
DEMO_SUPPORT_TOKEN=<choose-a-distinct-local-support-password>
AI_PROVIDER=mock
AI_API_KEY=
AI_SECONDARY_API_KEY=
```

- The opt-in `PUBLIC_DEMO_READ_ONLY=true` is appropriate only for a synthetic demo. With it off, do not expect anonymous access to app data. Protected reports and mutations still require authentication when it is on.
- The three role secrets must remain on the backend. Do not add them to the frontend, commit `.env`, paste real settings into screenshots, or give any private value a `VITE_` prefix. Use distinct strong credentials in hosted environments.
- `AI_PROVIDER=mock` runs without a paid or external AI connection. Live AI configuration is explained in [AI provider architecture](#47-ai-provider-architecture-and-resilience).
- The default Vite development origin is `http://localhost:5173`. Add another exact origin to the backend’s `CORS_ORIGINS` JSON array only if you need it. Keep local access on one hostname; the browser does not share a cookie between `localhost` and `127.0.0.1`.
- Optional pool settings: `APP_DB_POOL_SIZE`, `APP_DB_MAX_OVERFLOW`, and `APP_DB_POOL_TIMEOUT`. Size them for the target service and connection limits.

**Local PostgreSQL alternative:** create dedicated development and test databases and configure the equivalent `postgresql+psycopg://<user>:<encoded-password>@localhost:5432/<database>` values. Use the same Alembic and application commands below. A hosted Supabase project requires separately reviewed database roles, TLS and a compatible migration. Never use the local seeder or disposable test runner there.

### 2.3 Migrate and seed

From the repository root with the virtual environment active:

```bash
cd backend
alembic upgrade head
python -m scripts.seed --original-only
cd ..
```

The original-only fixture is the normal demo: three warehouses, 15 SKUs, 12 fictional suppliers, four inbound receipts and 28 orders. Dates are relative to the seed run. For an optional **separate local copy with historical orders**, configure a dedicated database, migrate it, and run:

```bash
cd backend
alembic upgrade head
python -m scripts.seed --with-history --confirm-database scp_demo_history --days 360 --random-seed 2045
cd ..
```

Replace `scp_demo_history` with the actual selected local database name. This command **replaces** the selected database’s application data with the original fixture plus synthetic history; it is not a non-destructive import. Populated targets require exact confirmation and a successful logical backup. Do not use it on an original development dataset you wish to preserve. The seed refuses hosted targets. Stop other writers before a planned local backup and reseed.

### 2.4 Start both services and sign in

Open two terminals from the project root:

```bash
# Terminal 1: activate the virtual environment first
python -m uvicorn app.main:app --app-dir backend --reload --port 8000
```

```bash
# Terminal 2
cd frontend
npm run dev
```

| Address | Use |
|---|---|
| `http://localhost:5173` | The local application |
| `http://localhost:8000/api/v1/health` | Backend and database health |
| `http://localhost:8000/docs` | Interactive OpenAPI (Swagger UI) |
| `http://localhost:8000/openapi.json` | Machine-readable API contract |

Open the role menu, choose Planner, Supervisor, or Support, and enter the matching password you set privately. Use **Sign Out** to revoke the current session. The Supervisor opens the dedicated dashboard; other authenticated roles start at Orders. The verified integrated build restores an unexpired session and permitted URL on refresh. Protected endpoints still validate the role on each request.

### 2.5 Run tests and build

Use only the **disposable** `TEST_DATABASE_URL`; backend integration tests apply migrations and reset its application tables between cases.

```bash
# From the repository root with the virtual environment active
cd backend
python -m pytest
cd ../frontend
npm test
npm run lint
npm run format:check
npm run build
```

The frontend production build type-checks and emits static assets in `dist`. For an independent hosted frontend, configure `VITE_API_BASE_URL` to the approved backend base ending in `/api/v1` before building, with no secrets. The local dev server proxies API calls to port 8000 without that variable.

### 2.6 Troubleshooting

| Symptom | Check next |
|---|---|
| Database refused or access denied | Start the local server, verify host and port, confirm schema names and privileges, and URL-encode the password. Use `SHOW GRANTS` for the exact local account if needed. |
| Missing table or stale schema | Verify the intended environment, then run `alembic upgrade head` from the backend directory. Do not seed a hosted connection. |
| Health is up but frontend cannot reach the API | Ensure the dev backend uses port 8000, check for a stale frontend API-base override, and use the exact allowed origin. With a nondefault backend port, configure the frontend to reach it explicitly and allow its origin. |
| Sign-in fails or refresh does not restore | Check the configured role password and browser cookie policy, stay on the same hostname, and check migration head. A temporary verification error can be retried. A real expiry, logout, or old process-local session after an upgrade requires sign-in. |
| No data after startup | Verify the development database, not the test database; initialize only a disposable local fixture. |
| Historical seed refuses to run | Verify the target is local, the exact name is confirmed, migration is current, and the native dump tool is installed. Do not bypass the backup guard. |
| Forecast says insufficient data | Expected for some SKU and site combinations. Use a documented historical scenario instead of adding fake operational orders. |
| AI provider fails or throttles | Reproduce in mock mode first. For live mode, check the configured endpoint and model, credentials and quota without exposing values; a secondary credential does not bypass quota. |

## 3. Application Features

These workflows separate **physical stock**, **planning commitments**, and **historical evidence**. A forecast, recommendation, or promised date is not a shipment. “Guest” below means the password-free, read-only demo when enabled; it is not anonymous access to every read endpoint.

### 3.1 Authentication and Role Management

Choose a role from the header menu. Planner, Support and Supervisor enter the selected role's configured password, while Guest needs none. The server verifies both the credential and selected role, rejects cross-origin mutations outside its allowed origins, and issues an opaque HTTP-only cookie. The database stores only the cookie hash, role and fixed expiration. On refresh or when another tab changes the role, the app verifies `/api/v1/me` before granting capabilities. A valid session retains the current authorized route; explicit role changes use the appropriate landing page. Successful switching revokes the prior session and clears role-scoped data; failed or canceled switching leaves it alone. The eight-hour expiry is not extended by rechecks. Temporary backend failures do not authorize a guest or revoke a valid session. A browser that blocks the session cookie cannot establish a session; revocation cannot be bypassed with client state.

| Capability | Guest demo | Support | Planner | Supervisor |
|---|:---:|:---:|:---:|:---:|
| Main Dashboard, catalog, orders, supply and exceptions public reads | Yes | Yes | Yes | Yes |
| Procurement, Shipment History and operational activity reads | No | Yes | Yes | Yes |
| Operational writes and shipment/planner actions | No | No | Yes | Yes |
| Customer communication drafting and history, exception summaries and SKU shortage insights **AI-POWERED** | No | Yes | Yes | Yes |
| Save customer communication **AI-POWERED** | No | Local only | Yes | Yes |
| AI Planning Studio **AI-POWERED**; statistical Forecasting | No | No | Yes | Yes |
| Supervisor Dashboard and Warehouse Intelligence Report **AI-POWERED** | No | No | No | Yes |

```mermaid
flowchart TD
    A["Open app or revisit a tab"] --> B["Validate session at /me"]
    B --> C{"Backend result?"}
    C -->|Valid| D["Set verified role and retain authorized route"]
    C -->|No valid session| E["Public demo if enabled; protected routes stay blocked"]
    C -->|Unavailable| F["Show verification failure or keep established role during recheck"]
    D --> G["Choose a different role"]
    E --> G
    G --> H["Confirm selected role and password"]
    H --> I{"Origin, credential and role valid?"}
    I -->|No| J["Reject; leave current session unchanged"]
    I -->|Yes| K["Rotate opaque cookie and revoke prior session"]
    K --> L["Verify new role; update navigation and reset API caches"]
    D --> M["Sign Out"]
    M --> N["Revoke stored session, clear cookie and remove protected data"]
```

### 3.2 Main Dashboard

Open **Dashboard** to triage the entire operation. Total orders includes every status; active orders includes Confirmed, Fulfilling and Partially Shipped. Open Exceptions counts unresolved exception records, not affected orders; High / Critical is its high-severity subset. Active Receipts counts Planned and In Transit; Delayed / Overdue counts active receipts whose estimated time of arrival (ETA) day is earlier than today or later than the original ETA day in the overview display's business time zone. Location and stock keeping unit (SKU) cards count catalog entries. The status distribution and exception-type charts use authoritative server totals over the complete dataset, not the first order page. Only the attention list is limited to five risk-sorted orders. The upcoming/overdue receipt panel links to receipt details; signed-in users also see the five recent audit entries and can open the audit log. Chart links lead to the relevant lists. This is a read-only view; successful operational mutations invalidate shared data and trigger refetch. Results that failed to load are not reported as valid totals.

```mermaid
flowchart TD
    A["Open Control Tower Overview"] --> B["Read all-order and unresolved-exception aggregates"]
    A --> C["Read catalog and active receipt inputs"]
    A --> D["Read five risk-sorted orders"]
    A --> E{"Signed in?"}
    E -->|Yes| F["Read five recent audit events"]
    E -->|No| G["Omit private activity"]
    B --> H{"Counts available?"}
    H -->|Yes| I["Render KPIs, status chart and exception chart"]
    H -->|No| J["Show retry and unavailable counts"]
    C --> I
    D --> K["Attention links to order details"]
    F --> L["Open Audit Log"]
    I --> M["Go to related orders, supply or exceptions"]
```

### 3.3 SKU Management

A stock keeping unit identifies a product consistently across warehouses, procurement and demand. From **SKUs**, find a product or create one with a unique code and name, optional unit of measure (UOM), and nonnegative lead time in days. Planner and Supervisor can edit name, UOM and lead time using the current version; the stable code is not edited by this operation. Catalog saves create or update the SKU, initialize its coordination row when created, and record an audit event; they do not create stock. The SKU detail is available to read roles and shows warehouse stock, inbound receipts, the allocation/ATP timeline, and SKU-specific exceptions. Order and shipment history are reached from their own order and outbound records; the SKU timeline does not reconstruct shipment history. The signed-in SKU shortage panel is **AI-POWERED** and advisory (see §4.4). Duplicate codes and stale versions are rejected; an empty SKU has no implied inventory or forecasts.

```mermaid
flowchart TD
    A["Open SKU catalog"] --> B{"View or manage?"}
    B -->|View| C["Select business SKU"]
    C --> D["Read stock, inbound, timeline and exceptions for SKU"]
    D --> E["Navigate to linked demand and supply records"]
    B -->|Manage| F{"Planner or Supervisor?"}
    F -->|No| G["Read-only"]
    F -->|Yes| H["Enter SKU details and version when editing"]
    H --> I{"Valid input, unused code on create, current version?"}
    I -->|No| J["Show validation or version conflict"]
    I -->|Yes| K["Write catalog and audit; refresh dependent views"]
```

### 3.4 Location Management

Warehouses keep physically distinct stock and inbound supply. From **Locations**, choose a warehouse to see stocked SKUs, active receipts, related exceptions, inventory distribution by product and detail tabs. The Supervisor Dashboard provides cross-warehouse performance comparisons; the location detail is not a second executive dashboard. Planner and Supervisor can create a location with unique code, name and a valid Internet Assigned Numbers Authority (IANA) time zone, or update name/time zone at the current version. Asia/Kolkata is the default. Arrival inputs are converted using the selected warehouse zone and timestamp instants are persisted in UTC; date-only fields such as a requested ship date remain calendar dates. An invalid time zone, duplicate code or stale edit fails explicitly. A catalog save is audited and does not transfer stock.

```mermaid
flowchart TD
    A["Open Locations"] --> B{"Select warehouse or configure?"}
    B -->|Select| C["Load stock, inbound and location exceptions"]
    C --> D["Inspect warehouse detail and linked receipts"]
    B -->|Configure| E{"Authorized to manage locations?"}
    E -->|No| F["Read-only"]
    E -->|Yes| G["Enter code, name, time zone and current version if editing"]
    G --> H{"Valid IANA zone, unique code and current version?"}
    H -->|No| I["Reject invalid or stale save"]
    H -->|Yes| J["Save catalog change, audit and refresh views"]
```

### 3.5 Inventory Management

Use **Supply → On-Hand Inventory** to inspect physical stock by SKU and warehouse. The Supervisor Dashboard separates on-hand, physically reserved, and unallocated stock; those are not separate columns in the On-Hand Inventory table. Select a SKU and warehouse. A Planner/Supervisor correction requires a nonzero signed quantity and a reason; the request refers to the current balance version. Under the SKU lock the server rejects a negative ending balance or stale version, creates a missing balance only with positive initial stock, and records an append-only adjustment transaction and audit entry. It replans the affected SKU before commit. Receipts and shipments use their own transaction categories instead of inventory adjustments. A reservation does not physically deduct stock. An inventory loss can invalidate holds, worsen promises and create exceptions; a gain can relieve them.

```mermaid
flowchart TD
    A["Select SKU and warehouse; enter signed delta and reason"] --> B["Authorize Planner or Supervisor and check replay key"]
    B --> C{"Valid references and nonzero adjustment?"}
    C -->|No| D["Reject without ledger change"]
    C -->|Yes| E["Lock SKU and read latest balance"]
    E --> F{"Version current and resulting stock nonnegative?"}
    F -->|No| D
    F -->|Yes| G["Write balance, inventory movement and audit"]
    G --> H["Recompute allocation and exceptions"]
    H --> I["Commit and refresh inventory, ATP and readiness"]
```

### 3.6 Inbound Receipt Management

Use **Supply → Inbound Receipts** to enter a receipt code, SKU, warehouse, positive quantity and ETA. This plans inbound stock without physically increasing it. Planner/Supervisor can mark a planned receipt In Transit, edit an active receipt with a reason and current version, or receive some or all remaining units. An active receipt whose current warehouse-local ETA day moved later than its original day or is before the local current date can generate a delay exception when allocated to an active line. A partial receipt remains In Transit with separate received and remaining quantities; only the remainder stays planned. Linked purchase order (PO) quantities cannot be independently edited, and linked cancellations go through Procurement. A cancellation closes only the remainder, preserves already credited units, and checks whether dependent lines were harmed. A terminal receipt cannot be edited; receiving more than the remainder fails, and exact replay does not post stock twice.

```mermaid
stateDiagram-v2
    [*] --> Planned
    Planned --> InTransit: Mark in transit or receive partially
    Planned --> Received: Receive all
    InTransit --> InTransit: Receive a partial increment
    InTransit --> Received: Receive final remainder
    Planned --> Canceled: Cancel open supply
    InTransit --> Canceled: Cancel remaining supply
    Received --> [*]
    Canceled --> [*]
```

```mermaid
flowchart TD
    A["Open active receipt and choose partial or remaining quantity"] --> B["Authorize and inspect idempotency key"]
    B --> C["Lock SKU scope and reload receipt / linked purchase order"]
    C --> D{"Open, current version and valid increment?"}
    D -->|No| E["Reject; no stock movement"]
    D -->|Yes| F["Append receipt event and credit only incremental on-hand"]
    F --> G{"Linked PO?"}
    G -->|Yes| H["Update line progress, status and purchase audit"]
    G -->|No| I["Replan using remaining future receipt supply"]
    H --> I
    I --> J["Recompute allocation, ATP inputs and exceptions; commit"]
```

### 3.7 Order Management

Create a draft with a unique order number, customer, priority, optional requested shipment date and preferred warehouse, and one or more product lines with positive quantities. A line may override the order's warehouse preference. Draft previews simulate planning without reserving stock. Planner or Supervisor confirms the order to start competing for allocation, then releases it to Fulfillment before ordinary shipment. Allowed edits are state-specific; a line cannot be reduced below what shipped, shipped lines cannot be deleted, and the last active line cannot be removed. Full and partial shipment use actual on-hand allocations; cancellation with a reason releases outstanding demand but does not undo historical shipments. Signed-in and enabled Guest read access includes order details, allocation explanations and persisted shipment history. Customer communication drafting is **AI-POWERED** and separate from fulfillment (see §4.3).

```mermaid
stateDiagram-v2
    [*] --> Draft
    Draft --> Confirmed: Confirm and allocate
    Confirmed --> Fulfilling: Release
    Fulfilling --> PartiallyShipped: Send some demand
    Fulfilling --> Shipped: Send all demand
    PartiallyShipped --> PartiallyShipped: Send more units
    PartiallyShipped --> Shipped: Finish demand
    Draft --> Canceled
    Confirmed --> Canceled
    Fulfilling --> Canceled
    PartiallyShipped --> Canceled
    Shipped --> [*]
    Canceled --> [*]
```

```mermaid
flowchart TD
    A["Create draft with one or more valid product lines"] --> B["Inspect nonbinding planning preview"]
    B --> C{"Confirm at current version?"}
    C -->|No| D["Keep draft; no stock is committed"]
    C -->|Yes| E["Add binding demand and compute line allocations"]
    E --> F["Release to fulfillment"]
    F --> G{"Physically allocated stock ready?"}
    G -->|No| H["Wait for stock, adjust plan or cancel remainder"]
    G -->|Yes| I["Ship validated quantities and deduct inventory"]
    I --> J{"Outstanding quantity remains?"}
    J -->|Yes| K["Keep partially shipped with new plans"]
    J -->|No| L["Complete shipment"]
    H -->|Cancellation| M["Close demand; reallocate released supply"]
```

### 3.8 Allocation Engine

The deterministic planner answers which confirmed lines can be supplied, from where, and when. Load the SKU, current positive physical inventory, open receipt remainders and live order lines in Confirmed, Fulfilling or Partially Shipped orders. Exclude canceled lines and terminal demand. A draft simulation adds the explicitly previewed lines **after** binding demand and never persists their allocations. Process High before Medium before Low, then confirmed timestamp (earlier first; absent last), order number, and line ID. At each location, consume buckets by availability date, preferring on-hand stock on the same day and sorting same-day receipts by code. Physical availability is the warehouse's local today; receipt availability is the later of its local ETA day and local today.

An explicit line preference, otherwise the order preference, fixes the location; the planner does not borrow from others to fulfill that line. With no preference, choose the site that supplies all units earliest; if no site can, choose the site with most units, then earliest last supplied day, then warehouse code. With no available stock, the first configured warehouse by code can hold the backorder; with no warehouse, the line is unassigned. An order with multiple lines may use different sites; one line is not split across sites by this allocation. Persist source, warehouse, receipt ID where relevant, quantity/date and line plan under sorted SKU locks, then update exceptions. Confirmations, eligible edits, cancellations, physical adjustments, receipts and shipments can trigger replanning.

**Example:** A site has 6 on hand and 4 inbound on Tuesday. An older High order for 8 consumes 6 on hand and 2 inbound, promising Tuesday. The next Medium order for 5 takes the remaining 2 inbound, backorders 3, and has no complete promise. At another site with all 5 available earlier, the Medium line would select that location if it had no fixed preference.

```mermaid
flowchart TD
    A["Load eligible demand, warehouses and positive supply for SKU"] --> B["Sort demand; build each warehouse's chronological buckets"]
    B --> C{"More lines?"}
    C -->|No| D["Persist binding plans and allocations; refresh exceptions"]
    C -->|Yes| E{"Outstanding quantity greater than zero?"}
    E -->|No| C
    E -->|Yes| F{"Explicit warehouse preference?"}
    F -->|Yes| G["Use specified warehouse only"]
    F -->|No| H["Simulate all warehouses with remaining buckets"]
    H --> I{"Any complete fulfillment?"}
    I -->|Yes| J["Earliest full date; warehouse code tie-breaker"]
    I -->|No| K["Most allocatable units; then date and code"]
    G --> L["Consume ordered buckets"]
    J --> L
    K --> L
    L --> M{"Entire line allocated?"}
    M -->|Yes| N["Promise last bucket date and record dependencies"]
    M -->|No| O["Record shortage without full promise"]
    N --> C
    O --> C
```

### 3.9 Available-to-Promise (ATP)

Available-to-Promise is the uncommitted portion of a SKU/site's time-phased supply after binding demand, not total physical stock and not a statistical inventory forecast. The server builds the same supply and allocation inputs, excludes drafts, subtracts allocated quantity from each corresponding on-hand or receipt bucket and accumulates the leftovers by day. For day `d`, `ATP(d) = Σ(supply in buckets available by d − binding allocations against those buckets)`. Dates show increments in eligible supply; no eligible buckets yields an empty series. A receipt can increase future ATP without increasing dispatchable stock today. A delayed receipt moves its ATP bucket; receiving part moves that increment to the physical bucket and leaves the remainder inbound. This computation is read-only and not a new reservation.

**Example:** 12 physical units, 9 allocated on hand, then a receipt of 10 units of which 4 are already allocated. ATP today is 3; ATP at receipt date is `3 + (10 − 4) = 9`. That future 9 cannot be dispatched now.

```mermaid
flowchart TD
    A["Choose SKU and warehouse"] --> B["Load physical balance, open receipts and binding demand"]
    B --> C["Run same deterministic allocation without drafts"]
    C --> D["Group allocated quantity by source bucket"]
    D --> E{"Eligible supply buckets exist?"}
    E -->|No| F["Return empty ATP series"]
    E -->|Yes| G["Subtract allocations from each source bucket"]
    G --> H["Sum residuals by availability day and accumulate"]
    H --> I["Show uncommitted quantity over time"]
```

### 3.10 Order Promising

The requested shipment date is a customer target, not a reservation priority. The calculated line promise is the final bucket availability date only when its outstanding quantity is fully allocated. The reason says whether the units are on hand, which inbound receipt completes the allocation, or how many units remain without supply. A Planner/Supervisor override with a reason sets or clears a separate effective date; it changes the promise and associated exception assessment, not allocations, stock or shipment eligibility. Where an order-wide promise is shown for remaining demand, every outstanding line must have an effective date; the order date is the latest of those dates. Once units have shipped, their timestamp comes from shipment history, not from a recalculated promise.

```mermaid
flowchart TD
    A["Compute allocations for outstanding line"] --> B{"Fully allocated?"}
    B -->|Yes| C["Calculated promise equals final bucket date"]
    B -->|No| D["Calculated promise absent; explain shortage"]
    C --> E{"Valid manual override on line?"}
    D --> E
    E -->|Yes| F["Present override as effective promise with reason"]
    E -->|No| G["Present calculated date or no date"]
    F --> H["Compare with requested date for exception rules"]
    G --> H
    H --> I{"Every open line has an effective date?"}
    I -->|Yes| J["Order-wide date is latest line date"]
    I -->|No| K["No complete order promise"]
```

### 3.11 Fulfillment Timeline

Open **ATP Timeline** on a SKU or an order’s SKU context, optionally narrowing to warehouses. The read-only timeline starts from present on-hand, adds current open inbound remainder by available day, subtracts dated allocations and shows backorders without pretending they have a date or subtracting those units twice. Canceled inbound may appear as a zero-supply event, and received supply is already represented in physical inventory, so it is not counted as an additional receipt on the timeline. Running balance is kept per warehouse. Actual shipment events are independently persisted and shown in Order Details or Outbound Shipment History, not fabricated from old allocations or mixed into the forward-looking balance. An empty selection shows no timeline events rather than inventing supply.

```mermaid
flowchart TD
    A["Select SKU and optional warehouse scope"] --> B["Load current stock, receipt states, allocations and backorders"]
    B --> C["Create dated positive supply and negative allocation events"]
    B --> D["Mark canceled receipts as zero; exclude received supply from future buckets"]
    C --> E["Sort by date and event type"]
    D --> E
    E --> F["Maintain separate running balances by warehouse"]
    F --> G["Show undated backorders without changing balance"]
    G --> H["For actual dispatch events, open persisted Shipment History"]
```

### 3.12 Exceptions Queue and Risk Scoring

The queue identifies active order lines that need attention and sorts/filters by exception type, severity and other operational criteria. Risk is deterministic, not AI. Labels identify the order, SKU/product and affected units or receipt/date evidence when known. **AI-POWERED** exception summaries and suggestions are optional for the authorized signed-in workflow and do not alter the rules below.

| Type | Base | Trigger |
|---|---:|---|
| Canceled receipt | 40 | A previously dependent line has more backorder, a later calculated date, or loses its previously calculated date after a receipt is canceled |
| Backorder | 30 | Positive backordered quantity after allocation |
| Late promise | 25 | Requested date supplied and effective promise missing or later than requested |
| Delayed receipt | 20 | Line depends on a receipt whose current warehouse-local ETA day moved beyond the original day or is overdue |
| High-priority shortage | 15 | High-priority line's on-hand allocation is below outstanding quantity, even if inbound covers it later |

`Risk = base + priority bonus + lateness bonus`. Priority adds 30 (High), 15 (Medium), or 0 (Low). The lateness bonus applies **only** to Backorder or Late Promise when a requested date exists: 30 if there is no effective date, otherwise `min(30, max(0, days late))`. Critical starts at 70, High at 50, Medium at 30; anything below 30 is Low. A High-priority late promise 4 days late scores `25 + 30 + 4 = 59` (High); a High-priority backorder with a requested date and no promise scores `30 + 30 + 30 = 90` (Critical). Overdue receipt risk does not accrue additional lateness points under the delayed receipt rule.

Replanning creates or refreshes one exception per line/type. When the condition clears, the existing issue is marked resolved; recurrence reopens that record with a fresh detection time. A canceled-receipt issue can remain open while the active line is still late or backordered. Legacy records are not rewritten to manufacture historical receipt attribution.

```mermaid
flowchart TD
    A["Replan an affected SKU or evaluate a canceled receipt"] --> B{"Active unshipped line with a plan?"}
    B -->|No| C["Resolve now-inactive conditions"]
    B -->|Yes| D["Evaluate lateness, backorder, delayed dependency and priority shortage"]
    A --> E{"Previously allocated receipt canceled and plan got worse?"}
    E -->|Yes| F["Flag canceled receipt impact"]
    E -->|No| G["Do not invent a cancellation impact"]
    D --> H["Calculate score and severity for active conditions"]
    F --> H
    H --> I{"Existing record for line and type?"}
    I -->|No| J["Create open exception"]
    I -->|Yes| K["Refresh or reopen existing record"]
    K --> L["Resolve cleared conditions and refresh risk views"]
    J --> L
```

### 3.13 Planner Actions

Planner and Supervisor execute these shared operations from the relevant workflows; read roles cannot apply them. Each operation requires a current version and reason, emits an audit record, and either succeeds with committed effects or leaves the existing plan unchanged. AI suggestions use the reviewed action workflow in §4 rather than bypassing these rules.

#### Expedite receipt

Select an existing Planned or In Transit receipt and supply an **earlier** ETA. The server checks the current receipt version and rejects a non-earlier ETA or terminal state. It changes the ETA (not quantity or physical stock), records the old and new time, and replans the SKU. The resulting effective date and exceptions follow the new allocation, not a guarantee that stock physically arrived.

```mermaid
flowchart TD
    A["Choose active receipt and new ETA; enter reason"] --> B["Lock affected SKU and reload receipt"]
    B --> C{"Version matches and new ETA is earlier?"}
    C -->|No| D["Reject without changing plan"]
    C -->|Yes| E["Update ETA and receipt version; audit"]
    E --> F["Replan dependent demand and refresh ATP/risk"]
```

#### Reassign fulfillment location

Choose an order line and candidate warehouse. The preview shows physical stock, other reservations, eligible incoming receipt quantities and resulting allocations without committing a change. On confirmation, the candidate must produce a strictly better plan (fewer backordered units, or an earlier available date with equal shortage). The server checks the order/line and current version under locks, then updates the line preference, records the comparison and replans that SKU. If another request changes the plan, reload and repeat the preview.

```mermaid
flowchart TD
    A["Choose order line and another warehouse"] --> B["Simulate current and candidate allocations"]
    B --> C["Review available units, backorder and dates"]
    C --> D{"Confirm with reason and current version?"}
    D -->|No| E["No change"]
    D -->|Yes| F["Recheck current plan under lock"]
    F --> G{"Strictly better than current plan?"}
    G -->|No| H["Reject proposed reassignment"]
    G -->|Yes| I["Save line preference, audit and replan"]
```

#### Override promised date

Select an order line, supply a manual date or clear the override, and enter the reason. A current version and an existing noncanceled line are required. Save the override separately from the calculated estimate, audit the before/after date, and recompute exceptions. The action itself does not change allocations or allow dispatch against future supply.

```mermaid
flowchart TD
    A["Set or clear a manually communicated date"] --> B["Check line, reason and current order version"]
    B --> C{"Valid request?"}
    C -->|No| D["Reject; preserve previous date"]
    C -->|Yes| E["Write manual date/reason and audit"]
    E --> F["Reassess exceptions without changing supply"]
```

#### Split shipment

Choose an eligible Confirmed, Fulfilling or Partially Shipped order and enter a reason to dispatch all currently shippable on-hand allocations. The shared service releases a Confirmed order before shipping, then uses the normal physical checks and shipment ledger. A split can finish the order if all outstanding units are dispatchable; nothing shippable returns an error and does not leave a release or stock movement committed. Use normal partial shipment quantities if the intent is to send fewer than all ready units.

```mermaid
flowchart TD
    A["Select order for split shipment and provide reason"] --> B{"Eligible state and current version?"}
    B -->|No| C["Reject request"]
    B -->|Yes| D{"Order still Confirmed?"}
    D -->|Yes| E["Release within the same transaction"]
    D -->|No| F["Validate allocated physical stock"]
    E --> F
    F --> G{"Any dispatchable units?"}
    G -->|No| H["Rollback with no shipment"]
    G -->|Yes| I["Post shipment, update stock and audit reason"]
    I --> J["Replan remaining demand and set shipment status"]
```

### 3.14 Outbound Management

Open **Supply → Outbound**. The order queue shows order/customer, SKU, warehouse, priority, ordered, shipped, outstanding, ready and waiting quantities, promise date and readiness. Full readiness means all outstanding units are physically ready; partial readiness means some are ready; none means waiting. Shipment progress (not shipped, partial, shipped) is separate. The summary reports fully/partly ready orders, partially/fully shipped orders and ready quantity within the selected filters. The server allocates a shared physical balance across eligible holds before applying the user's filters so filtering cannot free stock for a different order. Future inbound allocation is never a dispatch authorization.

Planner/Supervisor can view the order, release it, ship ready units, or select quantities for a partial shipment. Before posting, the backend verifies state, version, membership, on-hand allocation and physical balance. Each committed line writes actual quantity, location, timestamp and actor to shipment history, deducts on-hand, and posts shipment ledger and audit entries. Historical records are not inferred from today's plan; missing legacy metadata is not fabricated. Orders, inventory, allocation, exceptions and both dashboards then see the updated state.

```mermaid
flowchart TD
    A["Load outstanding lines, on-hand holds and physical balances"] --> B["Apply deterministic demand order before filters"]
    B --> C["Cap each line's ready units by outstanding, holds and available physical stock"]
    C --> D{"Ready quantity versus outstanding?"}
    D -->|All| E["Fully ready"]
    D -->|Some| F["Partially ready"]
    D -->|None| G["Waiting for stock"]
    E --> H["Apply view filters; show shipment progress separately"]
    F --> H
    G --> H
```

```mermaid
flowchart TD
    A["Release or choose full / partial shipment"] --> B["Require authorized role, current version and replay key"]
    B --> C{"Valid fulfillment state and enough allocated physical stock?"}
    C -->|No| D["Reject without posting movement"]
    C -->|Yes| E["Append shipment and deduct physical stock"]
    E --> F["Append inventory transaction and business audit"]
    F --> G["Set partial or complete status and replan"]
    G --> H["Commit; show actual dispatch in Shipment History"]
```

### 3.15 Supplier Management

Procurement uses a supplier catalog rather than inferring suppliers from warehouse stock. Sign in to open **Procurement → Suppliers**; Support reads, Planner/Supervisor manage. Enter unique code, name, optional contact details and SKU associations with nonnegative supplier lead times. Edits check the current version and can update the associated SKU set. Saving writes supplier metadata, associations and audit history; it does not place orders, move inventory, or apply an automatic lead-time calculation to a purchase order. Choose the supplier when creating a purchase order and enter its delivery details. Duplicate identifiers, invalid references or stale edits fail, leaving earlier data unchanged.

```mermaid
flowchart TD
    A["Sign in and open Suppliers"] --> B{"Read or manage?"}
    B -->|Read| C["Search suppliers and review SKU associations"]
    B -->|Manage| D["Enter identity, contacts, SKU links and lead times"]
    D --> E{"Planner access and valid version / references?"}
    E -->|No| F["Reject save"]
    E -->|Yes| G["Persist metadata and SKU associations; audit"]
    C --> H["Select supplier for a purchase order"]
    G --> H
```

### 3.16 Procurement and Purchase Orders

Sign in to see Procurement; Planner/Supervisor write, and Support is read-only. Create a draft with a supplier, optional PO number/notes and one or more lines identifying SKU, warehouse, ordered quantity and ETA. Approve, optionally mark Ordered, and record supplier confirmation with a reason. Per-line confirmation supplies a confirmed quantity and ETA for each line exactly once; it preserves requested quantities separately from current commitments. The legacy single-line quantity override remains compatible. Confirmation creates one linked Planned receipt per line in the same transaction, adding future supply but not on-hand. Marking receipt transit can move the PO to In Transit before it has any received units.

In **Inbound Receipts**, enter the actual delivered quantity, or receive all remaining units. The shared receipt transaction records each physical increment with ledger and audit entries, increments the linked line's received quantity and updates PO status/version. `Remaining = confirmed − received` for a live confirmed line. A partly received PO remains Partially Received until all confirmed lines are received. Cancel with a reason only while a remainder may be closed: preserve closed receipts, received quantities and existing stock; cancel only the open portions of remaining linked receipts. The fully received state rejects cancellation, including a stale legacy header whose receipts are already terminal. Exact replay does not double-credit inventory, while stale, oversized, or canceled requests reject. Legacy mismatches are addressed by a separate evidence-driven reconciliation of terminal receipt events and matching inventory ledger records; it never reposts inventory and inconsistent cases require review.

This is PO-level cancellation of the open remainder, not supplier return, stock reversal, invoice settlement or automated purchase creation. One line links to one receipt that can record multiple receiving increments; it is not a multi-document supplier logistics system.

```mermaid
stateDiagram-v2
    [*] --> Draft
    Draft --> Approved
    Approved --> Ordered
    Approved --> SupplierConfirmed
    Ordered --> SupplierConfirmed
    SupplierConfirmed --> InTransit: Mark linked receipt in transit
    SupplierConfirmed --> PartiallyReceived: Receive some confirmed quantity
    InTransit --> PartiallyReceived: Receive some confirmed quantity
    PartiallyReceived --> PartiallyReceived: Receive more while remainder is open
    SupplierConfirmed --> Received: Receive all confirmed quantity at once
    InTransit --> Received: Receive all confirmed quantity
    PartiallyReceived --> Received: Receive final remainder
    Draft --> Canceled
    Approved --> Canceled
    Ordered --> Canceled
    SupplierConfirmed --> Canceled
    InTransit --> Canceled
    PartiallyReceived --> Canceled: Keep prior receipts and close only remainder
    Received --> [*]
    Canceled --> [*]
```

```mermaid
flowchart TD
    A["Create and approve a versioned purchase order"] --> B["Confirm supplier quantity and ETA for every line with reason"]
    B --> C{"Complete and valid confirmation?"}
    C -->|No| D["No linked receipts or stock posted"]
    C -->|Yes| E["Create one planned receipt per line; plan inbound only"]
    E --> F["Receive an increment through Inbound Receipts"]
    F --> G{"Valid version, links and positive quantity within remainder?"}
    G -->|No| H["Reject or replay prior successful response"]
    G -->|Yes| I["Record physical receipt and inventory movement transaction"]
    I --> J["Update PO line quantities, header status and paired audit records"]
    J --> K["Replan SKU; update ATP, readiness and exceptions"]
    J --> L{"Cancel open remainder with reason?"}
    L -->|Yes| M["Close only unreceived quantities; never reverse received stock"]
    L -->|No| N["Continue receiving or keep complete state"]
```

### 3.17 Supervisor Dashboard

Open the Supervisor Dashboard with a verified Supervisor session. Unlike the broad Main Dashboard, its read model scopes warehouse, SKU, priority, severity, minimum risk and dates; issue pages do not limit the aggregate metrics. Inspect warehouses, active and affected orders, critical/high exceptions, backorders by UOM, delayed/overdue receipts, ready and partially shipped orders, and recorded shipment count. Compare warehouse stock/reserved/unallocated, inbound remainder, demand/backorders, readiness and exception severity; unassigned demand remains separate. Charts show exception severity, inventory, top backordered SKUs, fulfillment status, dispatch readiness and dated shipment/inventory movement history. Totals are grouped by UOM; a multi-warehouse order can appear in more than one warehouse's operational view while the scoped headline de-duplicates orders. Time filters apply to the relevant dated views, not a fabricated historical inventory snapshot.

Drill into the highest-risk issue, linked order or exceptions queue and use authorized Planner actions there. A warehouse/period selection also supports the optional **AI-POWERED** Warehouse Intelligence Report; the dashboard report preview, full report, copy and print/PDF flow are documented in §4.5. The dashboard's risk metrics and baseline issue recommendations are deterministic and do not require a model execution. No rows means empty results, not hidden data or automatic operational changes.

```mermaid
flowchart TD
    A["Open Supervisor Dashboard"] --> B{"Backend verified Supervisor?"}
    B -->|No| C["Deny access"]
    B -->|Yes| D["Apply warehouse, SKU, risk, priority and date scope"]
    D --> E["Read allocations, physical stock, open receipts, orders, issues and recorded movements"]
    E --> F["Scope and de-duplicate orders; group quantities by unit"]
    F --> G["Build KPIs, warehouse comparisons, charts and paged risk queue"]
    G --> H{"Inspect evidence or generate report?"}
    H -->|Evidence| I["Open linked order / exception and use permitted actions"]
    H -->|Report| J["Explicit AI report request with selected scope"]
    I --> K["Refresh views after committed work"]
```

## 4. AI-Powered Features

> **AI-POWERED** labels workflows that can call a live language model. Availability, quantities, allocation, promising, risk scores and statistical demand forecasts are calculated by deterministic application logic, not the language model. Mock mode is offline and deterministic; a live response is not guaranteed.

| Capability | What the model can influence | What it cannot do |
|---|---|---|
| Planner Note | Propose typed actions and identify referenced codes | Bypass resolution, preview, permissions, version checks or confirmation |
| Exception Summary | Explain a recorded exception and suggest review steps in prose | Change stored risk scores or execute a recommendation |
| Customer Communication Draft | Select a supported tone | Create shipment facts, send a message or change an order |
| SKU Shortage Insights | Reword advisory options for existing shortage records | Change shortage counts, supplier commitments or inventory |
| Warehouse Intelligence Report | Select briefing emphasis and rank approved recommendation IDs | Supply new operational facts, rerank the risk queue or apply a recommendation |

### 4.1 AI Planner Note: **AI-POWERED**

In AI Planning Studio, a Planner or Supervisor describes one or more changes in natural language. The backend supplies actual warehouses, named and active receipts, and named and active orders with their SKUs. The system prompt treats the note as untrusted input and asks for a JSON list containing the action type, relevant business codes, optional days or date, confidence, and explanation. Supported actions are receipt delay/expedite, warehouse reassignment, promised-date override and partial shipment. The parser validates structure and confidence, then resolves codes against the database. Unknown and ambiguous codes, including duplicate active SKU lines without a unique match, are not silently guessed. Mock mode and provider-unavailable fallback recognize supported note patterns; an unsupported offline request does not produce an executable action.

Preview runs the real domain services inside a rolled-back database savepoint and shows affected line plans, including quantity, promise and exception changes. Users can deselect actions and preview again, reject the proposal, or confirm the exact reviewed selection. Invalid or duplicate selection indices are rejected. Confirmation checks the preview hash, current entity versions and resulting plan; affected SKUs are locked in sorted order. A conflict or failed action rolls the batch back. Confirmation is the only step that commits operational changes; proposal decisions and AI interactions are recorded, and confirmed operations append their ordinary business audit records.

**Example note:** “PO-22 slips by 5 days, move order A104 to BOM, customer wants partial.” When those demo references resolve and prerequisites hold, the review displays a proposed five-day receipt delay, reassignment of the uniquely resolved line to BOM, and a partial shipment of physically shippable units. It does not assume the full quantity can ship. If the promise changed during review, the user must preview again before confirmation.

```mermaid
flowchart TD
    A[Planner or Supervisor enters note] --> B[Load referenced and active orders receipts and warehouses]
    B --> C[Request typed JSON through shared provider]
    C --> D{Provider available}
    D -->|No| E[Try deterministic parser for supported patterns]
    D -->|Yes| F[Validate structured action types and fields]
    E --> F
    F --> G{Usable response}
    G -->|No| H[Report invalid output or ask for clarification]
    G -->|Yes| I[Resolve codes and flag unknown or ambiguous actions]
    I --> J[Run domain services in rolled back savepoint]
    J --> K[Store proposal and show before and after]
    K -->|Change selection| J
    K -->|Reject| L[Record rejection without operations]
    K -->|Confirm| M[Validate selection hash versions and lock SKUs]
    M --> N{Reapplied rules and plan still match}
    N -->|No| O[Rollback and request new preview]
    N -->|Yes| P[Commit actions and append business audits]
```

### 4.2 AI Exception Summary: **AI-POWERED**

When an authenticated operator requests an explanation for an order with open exceptions, the backend gathers the order header, affected lines, their fulfillment plans, open exceptions, allocation sources and related receipt or warehouse evidence. The prompt asks for `what_happened`, `current_plan` and `next_best_actions`; one correction call may follow invalid JSON or schema output. If the provider is unavailable, the summary uses stored exception messages and recorded plans. If invalid output persists after correction, the request reports a format error rather than fabricating a summary.

The response also includes deterministic structured facts and recommendations grounded in the current records. Recommendations distinguish executable actions, requests for missing information, advice only and unavailable actions. Selecting a recommendation is not confirmation: any applicable change still goes through the normal action dialog and server-side rule/permission checks. Summary generation records an AI interaction; it changes no order, allocation or stock. Model-written explanations should be checked against the recorded facts.

**Example:** On a monitor order with four units available and two dependent on receipt R-101, the explanation can say which warehouse covers the four, identify the remaining inbound dependency, and suggest reviewing the receipt. A date change or shipment still requires an authorized action.

```mermaid
flowchart TD
    A[Request exception summary] --> B{Order and open exception exist}
    B -->|No| C[Return not found or no open exception]
    B -->|Yes| D[Load facts and build restricted JSON prompt]
    D --> E[Request explanation]
    E -->|Malformed| F[Request one corrected response]
    F -->|Still malformed| G[Return safe format error]
    E -->|Unavailable| H[Use stored exception text and plan]
    F -->|Unavailable| H
    E -->|Valid| I[Attach verified facts and classify recommendations]
    F -->|Valid| I
    H --> I
    I --> J[Log interaction and show advisory result]
    J -->|Operator chooses a change| K[Open normal action review and confirmation]
```

### 4.3 AI Customer Communication Draft: **AI-POWERED**

A user requests a draft on an order. The backend reads requested and outstanding quantities, actual shipment quantities, warehouse and dispatch date, current allocations, backorders, promises, inbound sources and documented risks. In particular, a shipment is a recorded event, not an inference from a past allocation. The model receives structured facts and may return only a supported tone (`neutral`, `reassuring` or `apologetic`). A deterministic formatter builds the actual statements and next-update guidance from the database facts. If the model is unavailable or the tone is invalid, a default tone is selected using recorded risk and shipment progress.

The operator can edit and copy the draft or explicitly save it to communication history. Saving records the operator and time; it does not send an email or apply any change to the order. Generation records an AI interaction, including use of fallback where applicable. Check the message before sharing it with a customer.

**Illustrative draft:** “Four of your six monitors shipped from Mumbai. Two are still outstanding and currently depend on inbound receipt R-101. We'll give you another update on the stated date.” The application inserts actual dates only where supported by the stored records.

```mermaid
flowchart TD
    A[Request customer draft on an order] --> B[Read real dispatches outstanding demand and inbound dependencies]
    B --> C[Send grounded facts for tone classification]
    C --> D{Supported tone returned}
    D -->|No| E[Choose deterministic tone]
    D -->|Yes| F[Format factual draft from verified data]
    E --> F
    F --> G[Log generation and present editable draft]
    G -->|Copy or dismiss| H[No history or operational change]
    G -->|Explicit save| I[Store edited text actor and timestamp in communication history]
```

### 4.4 AI SKU Shortage Insights: **AI-POWERED**

An authenticated operator can request insights across affected products or for one Stock Keeping Unit (SKU). The backend aggregates qualifying backordered demand, on-hand balances, open receipts and exceptions associated with the relevant order lines. Deterministic logic identifies affected scopes and proposes available types of mitigation, such as bringing forward inbound supply, reviewing stock at another warehouse, or prioritizing the most urgent order. The model receives those existing results and may return structured SKU codes with revised recommendation text. The application matches wording to known SKU codes; quantities and scope remain based on the backend. Missing, invalid or unavailable AI output leaves deterministic advice available. Generation logs an interaction and performs no operational writes.

**Example:** “SKU-1007: 11 units backordered. Confirm the next inbound opportunity before committing a date; review whether another warehouse has stock that is actually available.” Neither a transfer nor a revised promise is created.

```mermaid
flowchart TD
    A[Choose all affected products or one SKU] --> B[Aggregate backorders stock open receipts and scoped exceptions]
    B --> C{Eligible shortage exists}
    C -->|No| D[Return no shortage insights]
    C -->|Yes| E[Generate deterministic mitigation options]
    E --> F[Request structured SKU keyed wording]
    F --> G{Output valid and SKU recognized}
    G -->|Yes| H[Use revised advisory wording and preserve facts]
    G -->|No| I[Use deterministic advice]
    H --> J[Log result and show advisory insights]
    I --> J
```

### 4.5 AI Warehouse Intelligence Report: **AI-POWERED**

Supervisors can generate a warehouse intelligence briefing for all warehouses or one warehouse, using daily, weekly, monthly or custom date scope. Period-based shipment and receiving evidence is distinguished from a current snapshot of issues and readiness. The backend collects verified metrics, stored exception risk, dispatch and inbound evidence, and rule-generated recommendations. Only minimized aggregates and recommendation metadata are sent to the provider. It returns a permitted emphasis (`risk`, `dispatch`, `inbound` or `balanced`) and a ranking containing each provided recommendation ID exactly once. Oversized, invalid or ungrounded output is discarded; the report falls back to verified facts and rule-based ordering. The live model does not generate freeform operational prose or alter exception risk order. The private Supervisor report audit records scope/evidence metadata, provider route, outcome and actor without retaining remote response bodies.

The dashboard displays the executive summary, key findings, generation status and timestamp. **View Full Report** opens a separate scrollable dialog; **Copy Report** uses the saved report; **Download PDF** opens the browser print dialog, where the user can choose **Save as PDF**. These actions do not call the provider. Regeneration is explicit. If a newer request fails, the last successful report remains visible; changed filters do not retroactively change the saved report. It is a Supervisor-only advisory view, not a mutation or a forecasting feature.

**Example:** For a weekly Mumbai briefing, the report can emphasize dispatch readiness, list a rule-based action to review a high-risk inbound dependency, and show the relevant issue separately from the actual shipments recorded for that week.

```mermaid
flowchart TD
    A[Supervisor selects warehouse and period] --> B{Permitted scope and valid dates}
    B -->|No| C[Return access or scope error]
    B -->|Yes| D[Read current risks and period shipment receiving evidence]
    D --> E[Send minimized counts and candidate IDs]
    E --> F{Exact ID set and allowed emphasis}
    F -->|No or unavailable| G[Use balanced rules and verified facts]
    F -->|Yes| H[Rank supplied recommendations only]
    G --> I[Record private report audit and display summary]
    H --> I
    I -->|View copy or PDF| J[Use saved report without another request]
    I -->|Regenerate| K{New report succeeds}
    K -->|No| L[Retain last successful report]
    K -->|Yes| I
```

### 4.7 AI Provider Architecture and Resilience

Local setup defaults to `AI_PROVIDER=mock`. Set `AI_PROVIDER=openai` to use the OpenAI-compatible interface; for Gemini select its OpenAI-compatible `AI_BASE_URL` and an appropriate `AI_MODEL`. Configure `AI_API_KEY` and optionally a distinct `AI_SECONDARY_API_KEY` only on the backend. Both keys share the same configured model and endpoint; this is credential failover, not switching vendors or a way around quotas. `AI_TIMEOUT_SECONDS`, `AI_MAX_RETRIES` and `AI_RATE_LIMIT_PER_MIN` control behavior. In the supplied defaults, HTTP timeout is 15 seconds and the application token bucket is 30 per minute per actor where that call consumes the shared limit. Mock customer drafts and empty/local shortage paths do not need live provider calls.

With two distinct keys the transport makes at most two attempts per call. It favors the primary, with eligible credential rejection (401/403 without quota indication), transport failures and HTTP 5xx allowing a healthy alternative. A noneligible request error or malformed transport payload is not a reason to try another credential. With one key, transient retries are bounded by the configured retry budget and server cap. Transient and authentication failures cool the affected key independently (normally 10 and 60 seconds respectively). HTTP 429, explicit `Retry-After`, and recognized upstream quota indications pause the shared provider scope without switching credentials; recovery probes that same credential before opening the shared scope. Retry intervals use backoff and jitter where applicable. The in-process circuit breaker opens after five consecutive provider failures and permits one trial after 30 seconds; a shared quota cooldown is handled separately. Exception Summary can make a distinct corrective call after malformed structured output. This state is process-local, not a distributed quota guarantee.

Provider outputs are structurally validated before use; transactional workflows apply separate entity and rule checks. Configured key text is scrubbed from prompt/debug data where handled and rejected if echoed in live transport output. Backend credential route logging uses safe labels rather than key values. AI interaction audit includes provider/model, prompt version, latency, applicable decisions and sanitized outcomes; Supervisor report audit is intentionally separate. No frontend credentials are required. Avoid putting sensitive customer or operational details into free-form notes. Use deterministic fallbacks or an explicit safe error when a valid output cannot be produced.

```mermaid
flowchart TD
    A[Feature authorizes request and applies its rate limit] --> B{Live provider configured}
    B -->|No| C[Use mock or feature rules]
    B -->|Yes| D{Breaker and shared quota scope allow call}
    D -->|No| Z[Return feature fallback or safe error]
    D -->|Yes| E[Lease healthy primary or one recovery probe]
    E --> F{Eligible credential available}
    F -->|No| Z
    F -->|Yes| G[Call configured endpoint with timeout]
    G -->|Success| H[Validate schema and authoritative facts]
    H -->|Valid| I[Return validated result and log safe route]
    H -->|Invalid| Z
    G -->|Quota or retry instruction| J[Pause both keys; later probe the original key]
    J --> Z
    G -->|Eligible credential or temporary error| K[Cool failing key and check attempt budget]
    K -->|Healthy allowed alternative| L[Try secondary or bounded transient retry]
    L --> G
    K -->|Budget spent| Z
    G -->|Other request failure| Z
```

## 5. Forecasting and Predictive Analytics

Demand forecasting uses statistical methods, not generative AI. It advises Planner and Supervisor users and does not modify stock, allocation, Available-to-Promise (ATP), receipts, or purchase orders.

### 5.1 Demand Forecasting

Select a SKU, warehouse and horizon of **7, 14, 30, 60 or 90 days** and choose **Generate Forecast**. **Refresh** requests the same scope again. The chart compares historical booked demand with the estimated daily forecast and reports total quantity, average daily historical demand, recent trend, method and available reliability information. The API also marks data as operational, synthetic demo, mixed, or absent; metrics calculated from synthetic orders are demonstration evidence, not real-world accuracy.

The backend looks back up to 365 **completed warehouse-local calendar days**, excluding today. It books each order line by the later of order confirmation and line creation. The line's preferred warehouse wins over the order's preference; an unassigned line does not count toward any warehouse. Drafts and unconfirmed records contribute nothing. Ordinary qualifying lines count their latest requested quantity once even when partly fulfilled. A canceled order or removed line contributes only what had already shipped. For example, a canceled request for six units with two dispatched contributes two, not six plus two. This is a retrospective view of the current order record, not a reconstruction of historical field values at each forecast date. After the first positive observation, calendar dates without qualifying bookings are zeros, not fabricated orders. Forecasting requires at least `max(28, horizon)` such days and four positive demand days. Otherwise no quantities or error estimates are produced.

| Method | Implemented calculation |
|---|---|
| Trailing moving average | Forecast each future day using the mean of the last up to 14 calendar days. Seven days at 3 units and seven at 5 give 4 units/day and 28 over a seven-day horizon. |
| Damped Holt exponential smoothing | Initialize level `L₁ = y₁` and trend `T₁ = 0`. Update `Lₜ = 0.35 yₜ + 0.65 (Lₜ₋₁ + 0.9 Tₜ₋₁)` and `Tₜ = 0.20 (Lₜ − Lₜ₋₁) + 0.80 × 0.9 Tₜ₋₁`. The h-step forecast is `max(0, Lₜ + Tₜ × Σᵢ₌₁ʰ 0.9ⁱ)`. For example, a level of 17 and trend of 2 produce `17 + 2 × 0.9 = 18.8` the next day. |
| Croston with Syntetos–Boylan approximation | Update smoothed nonzero order size `z` and inter-demand interval `p` only on positive days, each with coefficient `0.20`; initialize from the first nonzero quantity and its gap from before day one. Daily forecast is `0.9 × z/p`. Size 8 every four days gives an illustrative estimate of 1.8 units/day. |

For method selection, the backend constructs up to five nonoverlapping full-horizon holdout blocks and expands the historical training window at each origin. With enough history and positive observations, it chooses the lowest mean absolute error (MAE) on earlier blocks. The intermittent method is eligible when at least half of the initial training days have zero demand. MAE is `Σ abs(actual − predicted) / N` in units per day; errors of 1, 2 and 3 have MAE 2. The final one or two holdout blocks are **not** used to choose the model; they estimate error only when enough positive demand is present. When comparison is unsupported, the default is moving average for regular history or Croston for sparse history. An estimate without sufficient holdouts is shown without a reliability score; no confidence interval is calculated. The chosen method uses the full available history for the final forecast and the displayed total sums rounded daily estimates.

Trend compares equal halves of the latest up to 56 days (ignoring the middle day if the sample is odd). The trend is stable when the absolute mean difference is no more than the larger of 0.1 units/day or 10% of the earlier mean; otherwise it is increasing or decreasing. Seasonal patterns can be visible in observed history, but there is no dedicated seasonal model.

```mermaid
flowchart TD
    A[Planner or Supervisor selects SKU warehouse and horizon] --> B[Read historical confirmed booked demand]
    B --> C[Attribute by recorded warehouse preference and handle cancellations]
    C --> D[Use completed local dates; fill gaps after first positive booking]
    D --> E{Enough calendar and positive demand days}
    E -->|No| F[Show insufficient data without predictions or error score]
    E -->|Yes| G{Enough chronological holdouts for comparison}
    G -->|No| H[Use moving average or sparse demand default]
    G -->|Yes| I[Rank eligible methods on earlier disjoint holdout blocks]
    I --> J[Evaluate independent later blocks only if supported]
    H --> K[Forecast from all available history]
    J --> K
    K --> L[Show daily and total estimates trend provenance and supported error]
    L --> M[Leave inventory and planning records unchanged]
```

### 5.2 Inventory Forecasting: future scope

Not implemented. Current inventory, active order commitments and inbound supply are visible elsewhere, but the forecast does not project daily closing inventory.

### 5.3 Predictive Stockout Detection: future scope

Not implemented. Existing exceptions and shortage insights reflect current operational evidence, not predicted stockout dates or probabilistic coverage.

### 5.4 Intelligent Replenishment Recommendations: future scope

Not implemented. Procurement can maintain suppliers and lead times and create purchase orders, but it does not turn a demand forecast into a suggested order quantity or replenishment date. AI Forecasting Insights is also not implemented; no language model interprets forecasts.

## 6. Search, Filters and Navigation

Use the sidebar to move between workspaces. A direct link does not grant access: session restoration completes before protected content loads, and the backend still enforces the role on each request. Read-only demo access does not require a password; audit, procurement records, dispatch history, and other protected views require the relevant reviewer role.

| Workspace | Search and filters | Sort and page behavior |
| --- | --- | --- |
| Orders | Case-insensitive order number or customer name; order status (Draft, Confirmed, Fulfilling, Partially Shipped, Shipped, Canceled); priority (High, Medium, Low); open exception type; From/To dates against Created, Requested Ship, or Promised Ship date. | Newest (default), Oldest, Earliest Promised (undated orders last), or Highest Risk (maximum open exception risk on each order). Server filters and counts the whole match before returning 20 rows per page. |
| Exceptions Queue | Open (default), Resolved, or All; exception type (Late Promise, Backorder, Delayed Receipt, Canceled Receipt, or High Priority Shortage); order priority. A direct exception link can target one record. | Highest risk first, then earliest detection and stable record ID; 20 rows per page. The queue's KPI cards describe the current page and filters, not the full-system dashboard totals. |
| Supply: On-Hand Inventory | SKU and location. | Inventory balance table, not a server-paged queue. |
| Supply: Inbound Receipts | SKU, location, and receipt status (Planned, In Transit, Received, Canceled). A partially received, still-active receipt is displayed with received and remaining quantities; it can still match the underlying In Transit filter. | A focused receipt link bypasses normal list filters; **Show all receipts** exits that view. |
| Supply: Outbound Orders | Order number, customer, SKU code, or product name; SKU, warehouse, order priority, dispatch readiness, and shipment progress. Readiness and progress are separate filters: availability now is different from what's already shipped. | Rows follow the allocation engine's active-demand ordering. Server paging (50 rows by default); changing a queue filter resets page 1. Queue totals and readiness summaries use the filtered dataset, not just the page. |
| Supply: Shipment History | Inclusive From/To shipment dates in IST; normally shares the queue's search, SKU, warehouse, priority, and progress filters, but not readiness. **View Shipment History** can pin a single order and retains the history date range. | Newest recorded dispatch first (ID tie-break), server paging (50 rows by default). Queue **Clear Filters** and history **Clear Filters** affect their own controls; history clears dates without clearing shared queue filters. Invalid date ranges are blocked before a request. |
| SKUs | Product name or SKU code; All availability, Available, or Shortage; warehouse. | Warehouse changes the on-hand figure; shortage visibility uses actual backorder information, not just positive physical stock. The filtered list is paginated locally (10 rows). |
| Locations | The cross-location inventory grid searches product name or SKU code and shows the first 20 matching SKU rows. Select a warehouse card for its detail. | SKU and location details page open exceptions separately, using an API scope for that entity rather than filtering a globally clipped list. |
| Procurement | Suppliers: supplier code or name. Purchase Orders: PO number and status (Draft, Approved, Ordered, Supplier Confirmed, In Transit, Partially Received, Received, Canceled). | The active tab determines the meaning of Search. The New Purchase Order supplier picker uses the supplier list independently of the filtered page search. |
| Audit Log | Entity Type, Activity Type, Performed By (actor), and Role. Examples: order, receipt, purchase order, shipment action, and PO receipt reconciliation. | Newest first or Oldest first; server pages of 20. **Clear Filters** resets the query. Expand an event to see business details, change comparison, technical payload, and a related record link where available. |
| Supervisor Dashboard | Warehouse, SKU, severity, order priority, minimum risk (whole number 0–100), and date range. Click a severity in the chart for a drill-down; Refresh reruns the current scope. | Critical issues are paginated independently (15 per page). Changing dashboard filters does not regenerate an AI report. |
| Supervisor Warehouse Intelligence Report **AI-POWERED** | All warehouses or one warehouse; Daily (today), Weekly (week to date), Monthly (month to date), or custom From/To dates in IST. | Report scope is separate from dashboard issue filters. View, copy, or print/export an existing report without new generation. |
| Forecasting | Select a SKU, warehouse, and a 7-, 14-, 30-, 60-, or 90-day forecast horizon. | **Generate Forecast** submits the selected scope; **Refresh** refetches that scope. Changing scope does not relabel a prior forecast as the new result. |

Orders, Exceptions, Audit and Supervisor filters are represented in the URL. For example, an Orders link can carry `status=CONFIRMED&priority=HIGH&sort=risk`, and Audit can retain `entity_type=order&action=ORDER_CONFIRM&page=2`. Local controls, such as most Supply filters, are not all encoded in URLs. Orders date creation filtering uses IST day boundaries; requested/promised ship dates are date-only, not UTC timestamps. Reversed date ranges are rejected rather than silently reinterpreted.

### Related records and deep links

- Orders use the business identifier in the URL, e.g. `/orders/O-2001`. Older internal numeric order URLs still resolve and are replaced with the canonical order-number route when possible. Refreshing a permitted detail link does not send the reviewer back to their role's landing page.
- Dashboard status charts drill into an Orders filter. Risk rows, Exception actions, and available Audit/report links lead to the affected order or exception rather than a generic list.
- From a SKU or location, use the related exceptions list or fulfillment timeline to inspect affected demand. From a purchase order, expand **View PO lines** and open the relevant inbound receipt. Receipt links use `/supply?tab=receipts&receipt_id=<receipt-id>`.
- Use **View Order** and **View Shipment History** from Outbound to inspect the promise and recorded dispatches separately. Changing the filters changes the view, not inventory, receipts, orders, or the audit trail.

```mermaid
flowchart TD
  Link["Open sidebar module or a deep link"] --> Session["Restore and verify cookie with backend"]
  Session --> Access{"Role permits this view?"}
  Access -- "No" --> Notice["Public view or sign-in / role restriction"]
  Access -- "Yes" --> Scope["Read filter controls and supported URL parameters"]
  Scope --> Valid{"Date / scope valid?"}
  Valid -- "No" --> Error["Show validation message; do not issue invalid query"]
  Valid -- "Yes" --> Query["Fetch scoped list / aggregate"]
  Query --> Page["Render matching page and available related links"]
  Page --> Change["Change filter, clear it, or choose a page"]
  Change --> Scope
  Page --> Entity["Open exact order, exception or receipt"]
  Entity --> Session
```

## 7. Audit Logging and Traceability

DeepFabric keeps the current operational position and the sequence of events behind it separate. An order’s current allocations can change; an earlier shipment or previously credited receipt must not be rewritten to match that plan.

| Record | What it establishes |
|---|---|
| Operational audit | Request identifier, actor, role, action, entity, reason where applicable, before/after facts where the operation supplies them, and event time. This provides a business trail rather than full snapshots for every row and mutation. |
| Inventory transaction ledger | Signed movement, stock balance after the movement, SKU/warehouse, actor, reason, movement type and reference to the source event where available. Positive receipt postings, negative shipment postings and signed adjustments reconcile independently of the plan. |
| Shipment history | Actual dispatched quantity, item, warehouse, order/line, shipment type, actor, reason and dispatch time. Current allocations are not used to infer past shipments. |
| Receipt events | Each actual received increment is recorded. Partial increments are separate; the terminal receipt transition is still distinguishable. Cancellation of the remainder does not delete receiving events. |
| AI interaction trail | Proposal/summary and advisory interaction metadata, provider route or fallback where logged, versions/structured output where applicable, and operational confirmation records separately. A generated answer is not evidence an action occurred. |
| Private Supervisor report audit | Separate restricted record of report generation, inputs/parsed results and provider outcome. Not exposed via the general Planner AI history. |

A Supervisor’s inherited Planner permissions do not relabel the audit actor as a Planner. Timestamps for instants use UTC (Coordinated Universal Time) for storage; the frontend presents business timestamps in IST (India Standard Time) where applicable. Warehouse-local dates are calculated from IANA timezones; a date-only request or promise is not converted as a timestamp. Append-only is the application’s operational behavior and should be backed by hosted least-privilege grants. This is not a claim of a cryptographically tamper-evident ledger.

```mermaid
flowchart TD
  A["Authorized request with actor, role and request ID"] --> B{"Valid state, version and business input?"}
  B -- "No" --> C["Reject; there is no successful business event to record"]
  B -- "Yes" --> D["Lock affected SKU and resource rows where required"]
  D --> E["Capture relevant before values"]
  E --> F["Apply domain change"]
  F --> G{"Which evidence does this action produce?"}
  G -- "Stock movement" --> H["Append signed inventory posting and post-movement balance"]
  G -- "Shipment / receipt" --> I["Append the shipment or incremental receipt event"]
  G -- "Other action" --> J["Retain entity and change facts"]
  H --> K["Append operational audit with after values and reason"]
  I --> K
  J --> K
  K --> L{"Result and transaction valid?"}
  L -- "Yes" --> M["Commit records together where this workflow is atomic"]
  L -- "No" --> N["Rollback operational change and uncommitted history"]
  M --> O["Resolve human-readable entity references in Audit, Supply and Orders"]
```

## 8. Complete System Architecture

A single-page application (SPA) presents workspaces such as Orders, Supply, Exceptions, Procurement, Forecasting and role-specific dashboards. Related-entity links and filter state use application routes; Redux owns the verified role and Redux Toolkit Query (RTK Query) owns remote state. Components render loading, error, empty, and confirmed results; they do not allocate inventory or approve actions locally.

The FastAPI service owns versioned REST contracts and authorization. Routing validates transport, schemas, role and origin when required. Services orchestrate transactional workflows such as receipt receiving or shipping. Repositories perform reads, writes, and locking. Pure engines take explicit facts and produce deterministic allocation/ATP or statistical demand projections. SQL is the source of truth for operational data. The AI adapter receives bounded facts and returns proposals or advice; action execution still uses normal domain validation. Structured request logs, operational audit, shipment events, the inventory ledger and private AI trails serve different purposes.

### Overall architecture

```mermaid
flowchart LR
  U["Planner · Supervisor · Support · read-only demo"] --> UI["React workspaces and navigation"]
  UI <--> RTK["Redux role and RTK Query cache"]
  RTK <-->|"HTTPS or localhost API proxy"| HTTP["Versioned FastAPI REST"]
  HTTP --> A["Session, role, origin, request validation"]
  A --> S["Use-case services"]
  S --> Q["Repositories and SQL transactions"]
  Q <--> DB[("MySQL / PostgreSQL")]
  S --> D["Deterministic allocation, ATP, exceptions"]
  S --> F["Statistical demand forecasting"]
  S --> AI["AI-POWERED provider adapter or deterministic fallback"]
  AI <-->|"Bounded request / structured result"| P["Optional Gemini or OpenAI-compatible provider"]
  S --> E["Audit, movements and history"]
  E --> Q
```

### Frontend-to-backend request lifecycle

```mermaid
sequenceDiagram
  actor R as Reviewer
  participant U as Page and route
  participant C as RTK Query
  participant A as API
  participant D as Database
  U->>A: Validate existing cookie with /me
  A-->>U: Verified role, guest, or temporary failure
  alt Role permits the page
    R->>U: Open, filter or confirm
    U->>C: Query or mutation with current input
    C->>A: REST request with applicable credentials and key
    A->>D: Read or execute validated transaction
    D-->>A: Result or conflict
    A-->>C: Typed response or structured error
    alt Successful change
      C->>C: Invalidate affected cached readers
      C-->>U: Display returned and refreshed state
    else Stale or invalid request
      C-->>U: Explain rejection and reload where appropriate
    end
  else Role not verified or not allowed
    U-->>R: Wait, retry, or show sign-in/access state
  end
```

### Backend layers

```mermaid
flowchart TD
  A["HTTP and request ID middleware"] --> B["Router: schemas, status codes and role dependencies"]
  B --> C["Service: use case, invariants and transaction scope"]
  C --> D["Pure engines: calculation without HTTP, SQL or AI"]
  C --> E["Repositories: SQL reads, locks and persistence"]
  E --> F["Relational models, keys, migrations and database"]
  C --> G["External AI adapter: deadline, retry and validation"]
  C --> H["History and audit append operations"]
  H --> E
  D --> C
  G --> C
  C --> B
```

### Authentication architecture

```mermaid
flowchart TD
  A["Browser starts or receives a tab signal"] --> B["Backend verifies opaque cookie through /me"]
  B --> C{"Active stored digest and role?"}
  C -- "Yes" --> D["Keep verified role and authorized URL"]
  C -- "Missing / expired / revoked" --> E["Guest or sign-in prompt; no protected data"]
  C -- "Store unavailable" --> F["Offer retry, not an invented session or revocation"]
  E --> G["Reviewer selects role and submits its private password"]
  G --> H{"Allowed origin, credentials and rate limit?"}
  H -- "No" --> I["Reject; no role upgrade"]
  H -- "Yes" --> J["Rotate backend session, revoke prior cookie, issue opaque HttpOnly cookie"]
  J --> B
  D --> K["Authorize each operation separately"]
  D --> L["Explicit logout revokes stored session and clears cookie"]
```

### Database transaction flow

```mermaid
flowchart TD
  A["Accepted operational mutation"] --> B["Begin database transaction"]
  B --> C{"Replay or conflict already recorded?"}
  C -- "Valid replay" --> D["Return prior response"]
  C -- "No replay" --> E["Acquire relevant SKU and resource locks"]
  E --> F{"Latest version and operation still valid?"}
  F -- "No" --> G["Reject and rollback"]
  F -- "Yes" --> H["Change business rows; post ledger/event if needed"]
  H --> I["Recompute affected plans and exception state"]
  I --> J["Append audit and finalize idempotency result where used"]
  J --> K{"Successful commit?"}
  K -- "No" --> G
  K -- "Yes" --> L["Return authoritative result for cache refresh"]
```

### AI integration architecture — AI-POWERED

```mermaid
flowchart TD
  A["Authorized note, order, SKU, or report scope"] --> B["Read relevant records and build structured facts"]
  B --> C["Construct bounded prompt and output contract"]
  C --> D{"Mock or eligible live provider?"}
  D -- "Mock / unavailable" --> E["Use deterministic output where that feature supports it"]
  D -- "Live" --> F["Shared credential, timeout, quota and retry policy"]
  F --> G{"Valid structured result grounded in current facts?"}
  G -- "No" --> E
  G -- "Yes" --> H["Advisory result or actionable proposal for review"]
  E --> H
  H --> I{"Operational proposal?"}
  I -- "No" --> J["Show advice and retain applicable AI audit"]
  I -- "Yes" --> K["Preview with no lasting operational writes"]
  K --> L{"Explicit confirmation and unchanged valid state?"}
  L -- "No" --> M["No operational change"]
  L -- "Yes" --> N["Execute through the same authorized domain service"]
  N --> O["Commit operational audit and authoritative result"]
```

### Cross-module data dependencies

```mermaid
flowchart LR
  SUP["Suppliers and PO confirmations"] --> REC["Inbound receipts"]
  REC --> FUT["Remaining eligible inbound"]
  REC -- "Actual increment" --> PH["Physical inventory"]
  REC -- "Linked receipt progress" --> SUP
  ORD["Order lifecycle, lines, dates and warehouse preferences"] --> DEM["Binding demand"]
  PH --> AL["Allocation and ATP"]
  FUT --> AL
  DEM --> AL
  AL --> PP["Promises and fulfillment timeline"]
  AL --> EX["Exceptions and risk"]
  PH --> OUT["Outbound readiness"]
  AL --> OUT
  OUT -- "Actual dispatch" --> PH
  OUT -- "Recorded shipment" --> HIS["Shipment history and movements"]
  DEM --> FC["Statistical demand forecast"]
  PP --> MON["Operational dashboards"]
  EX --> MON
  OUT --> MON
  HIS --> MON
  EX --> AI["AI-POWERED advice and reports"]
  HIS --> AI
```

The deployable architecture separates the compiled frontend, the API, and the database. Only the API has database and optional provider credentials. See [Deployment](#18-deployment) for the hosted workflow and version boundaries.

## 9. Technology Stack

| Technology | Purpose and reason |
|---|---|
| React 18 and TypeScript | Component-based workflows and typed client contracts, so orders, receipts, filters and dialogs use consistent data shapes. |
| React Router | Direct links, client-side navigation and role-aware route behavior without a full reload for each workspace. |
| Redux Toolkit and React Redux | Central verified role state and connection to the React presentation layer. |
| RTK Query | Fetching, cache lifetimes and invalidation across multiple screens that read the same data; it is not the authority for operational quantities. |
| Vite | Local dev server with an API proxy, and optimized static production assets. |
| Python, FastAPI and Uvicorn | Typed, versioned HTTP contracts, validation, request handling and a deployable ASGI service. |
| Pydantic and Pydantic Settings | Request/response validation and environment-driven configuration. |
| SQLAlchemy | Repository queries, mapping existing rows, transactions, version checks and database-appropriate locking. |
| MySQL / PyMySQL; PostgreSQL / Psycopg | MySQL is the primary local relational database; PostgreSQL compatibility reuses the same domain logic and supports Supabase hosting. |
| Alembic | Versioned, reviewable database schema changes instead of implicit production table creation. |
| HTTPX and an OpenAI-compatible API adapter | Deliberate HTTP timeouts, bounded retry and credential routing. Google Gemini is supported via its compatibility endpoint; mock mode never needs an external provider. |
| Python statistical methods | Explainable deterministic demand forecasting and chronological validation without separate model-serving infrastructure. |
| Vitest, Testing Library, jsdom, pytest, and Chromium | Component interactions and cache coverage, API/data regressions and actual browser workflows. |
| Ruff, mypy, ESLint, Prettier, and TypeScript checks | Shared code quality, type and format checks. Passing tools does not mean all structural guidelines are met. |
| GitHub, Render, and Supabase | Source and review history, web/API hosting, and managed hosted PostgreSQL, respectively. |

## 10. Database Design

The schema below follows the Alembic revisions at application head `75b1f0e419c2`, not an inferred ORM-only schema. There are **24 application tables**. Alembic keeps its own `alembic_version` bookkeeping table; it is not business data.

- **Platforms:** Local development is MySQL-first. PostgreSQL is supported, including the separately provisioned Supabase deployment schema. `DATETIME` below means SQLAlchemy's timezone-naive date/time type: MySQL `DATETIME` and PostgreSQL `TIMESTAMP WITHOUT TIME ZONE`. Application timestamps represent UTC; day-only `DATE` values are business dates, not UTC instants. Quantity and version fields are integer units or counters.
- **Keys and nulls:** A nullable column is marked **Yes**. `PK`, `FK`, and `UQ` identify primary keys, foreign keys, and unique keys. Index lists show explicit Alembic indexes; primary/unique constraint indexes and any automatic MySQL FK support indexes are not repeated. With no explicit FK deletion action, the database default applies; only `CASCADE` edges are marked as such.
- **Type notation:** `ENUM(name)` names a closed state set; permitted values are listed below. `JSON` stores structured records, not an implied relation. `now()` and the receipt's `0` are database defaults where shown; other lifecycle defaults may be supplied by the application, not DDL.
- **Versioned entities:** SKU, warehouse, inventory balance, receipt, order, supplier and purchase-order rows carry integer versions. An order line is edited through its versioned parent; it has no separate version column. Receipt and PO versions are tracked separately, and linked operations validate their relevant state. The same is true of business ID validation: source-specific rules stay in services unless a DB key is explicitly listed.

### Entity–relationship diagram

Every drawn edge is backed by a declared foreign key. Solid marks an identifying relationship (the FK is the child key); dashed marks other declared relationships. Optionality on the parent side means the FK can be null. Audit entity references, inventory transaction references and AI JSON snapshots are intentionally **not** FK edges. Unconnected audit, idempotency, session and report entities are independent stores.

```mermaid
erDiagram
    SKUS {
        int id PK
        string sku_code UK
    }
    LOCATIONS {
        int id PK
        string code UK
    }
    SKU_LOCKS {
        int sku_id PK, FK
    }
    INVENTORY_BALANCES {
        int id PK
        int sku_id FK
        int location_id FK
        int on_hand_qty
    }
    INVENTORY_TRANSACTIONS {
        int id PK
        int sku_id FK
        int location_id FK
        enum tx_type
    }
    RECEIPTS {
        int id PK
        string receipt_code UK
        int sku_id FK
        int location_id FK
        enum status
    }
    RECEIPT_EVENTS {
        int id PK
        int receipt_id FK
        string event_type
    }
    ORDERS {
        int id PK
        string order_number UK
        enum status
        int preferred_location_id FK
    }
    ORDER_LINES {
        int id PK
        int order_id FK
        int sku_id FK
        int preferred_location_id FK
    }
    ALLOCATIONS {
        int id PK
        int order_id FK
        int order_line_id FK
        int sku_id FK
        int location_id FK
        enum source_type
        int receipt_id FK
    }
    LINE_PLANS {
        int id PK
        int order_id FK
        int order_line_id FK, UK
        int sku_id FK
        int planned_location_id FK
    }
    SHIPMENTS {
        int id PK
        int order_id FK
        int order_line_id FK
        int location_id FK
    }
    ORDER_EXCEPTIONS {
        int id PK
        int order_id FK
        int order_line_id FK
        int sku_id FK
    }
    ORDER_COMMUNICATIONS {
        int id PK
        int order_id FK
    }
    SUPPLIERS {
        int id PK
        string code UK
    }
    SUPPLIER_SKUS {
        int id PK
        int supplier_id FK
        int sku_id FK
    }
    PURCHASE_ORDERS {
        int id PK
        string po_number UK
        int supplier_id FK
        enum status
    }
    PURCHASE_ORDER_LINES {
        int id PK
        int purchase_order_id FK
        int sku_id FK
        int location_id FK
        int receipt_id FK
    }
    AUDIT_LOG {
        int id PK
        string role
        string action
    }
    AI_INTERACTIONS {
        int id PK
        enum feature
    }
    AI_PROPOSALS {
        int id PK
        int interaction_id FK
        enum status
    }
    SUPERVISOR_REPORT_AUDIT {
        int id PK
    }
    IDEMPOTENCY_KEYS {
        int id PK
        string endpoint
    }
    REVIEWER_SESSIONS {
        string token_digest PK
        string role
        datetime expires_at
    }
    SKUS ||--o| SKU_LOCKS : "sku_id"
    LOCATIONS ||..o{ INVENTORY_BALANCES : "location_id"
    SKUS ||..o{ INVENTORY_BALANCES : "sku_id"
    LOCATIONS ||..o{ INVENTORY_TRANSACTIONS : "location_id"
    SKUS ||..o{ INVENTORY_TRANSACTIONS : "sku_id"
    LOCATIONS ||..o{ RECEIPTS : "location_id"
    SKUS ||..o{ RECEIPTS : "sku_id"
    RECEIPTS ||..o{ RECEIPT_EVENTS : "receipt_id"
    LOCATIONS |o..o{ ORDERS : "preferred_location_id"
    ORDERS ||..o{ ORDER_LINES : "order_id"
    LOCATIONS |o..o{ ORDER_LINES : "preferred_location_id"
    SKUS ||..o{ ORDER_LINES : "sku_id"
    LOCATIONS ||..o{ ALLOCATIONS : "location_id"
    ORDERS ||..o{ ALLOCATIONS : "order_id"
    ORDER_LINES ||..o{ ALLOCATIONS : "order_line_id"
    RECEIPTS |o..o{ ALLOCATIONS : "receipt_id"
    SKUS ||..o{ ALLOCATIONS : "sku_id"
    ORDERS ||..o{ LINE_PLANS : "order_id"
    ORDER_LINES ||..o| LINE_PLANS : "order_line_id"
    LOCATIONS |o..o{ LINE_PLANS : "planned_location_id"
    SKUS ||..o{ LINE_PLANS : "sku_id"
    LOCATIONS ||..o{ SHIPMENTS : "location_id"
    ORDERS ||..o{ SHIPMENTS : "order_id"
    ORDER_LINES ||..o{ SHIPMENTS : "order_line_id"
    ORDERS ||..o{ ORDER_EXCEPTIONS : "order_id"
    ORDER_LINES ||..o{ ORDER_EXCEPTIONS : "order_line_id"
    SKUS ||..o{ ORDER_EXCEPTIONS : "sku_id"
    ORDERS ||..o{ ORDER_COMMUNICATIONS : "order_id"
    SKUS ||..o{ SUPPLIER_SKUS : "sku_id"
    SUPPLIERS ||..o{ SUPPLIER_SKUS : "supplier_id"
    SUPPLIERS ||..o{ PURCHASE_ORDERS : "supplier_id"
    LOCATIONS ||..o{ PURCHASE_ORDER_LINES : "location_id"
    PURCHASE_ORDERS ||..o{ PURCHASE_ORDER_LINES : "purchase_order_id"
    RECEIPTS |o..o{ PURCHASE_ORDER_LINES : "receipt_id"
    SKUS ||..o{ PURCHASE_ORDER_LINES : "sku_id"
    AI_INTERACTIONS ||..o{ AI_PROPOSALS : "interaction_id"
```

### Catalog and warehouses

#### `skus`

Product catalog; parent for order demand, procurement, the stock ledger, and replanning.

| Column | SQL type | Null? | Meaning |
| --- | --- | :---: | --- |
| `id` | `INTEGER` | No | Internal row identifier, generated by the database. |
| `sku_code` | `VARCHAR(64)` | No | Stable business SKU identifier. |
| `name` | `VARCHAR(255)` | No | Display name. |
| `unit_of_measure` | `VARCHAR(32)` | Yes | Optional stored UOM (API name: uom). |
| `lead_time_days` | `INTEGER` | No | Product-level lead time in days. |
| `version` | `INTEGER` | No | Optimistic concurrency counter, initialized to 1 by the application. |
| `created_at` | `DATETIME` | No | Creation/event timestamp. DB default: `now()`. |
| `updated_at` | `DATETIME` | No | Last update timestamp. DB default: `now()`. |

**PK:** `id`. **UQ:** (`sku_code`). **Explicit indexes:** `uq_skus_code_ci` (`lower(sku_code)`), PostgreSQL-only unique expression index.

#### `locations`

Warehouse catalog, including each warehouse’s IANA time zone.

| Column | SQL type | Null? | Meaning |
| --- | --- | :---: | --- |
| `id` | `INTEGER` | No | Internal row identifier, generated by the database. |
| `code` | `VARCHAR(64)` | No | Stable business warehouse code. |
| `name` | `VARCHAR(255)` | No | Display name. |
| `timezone` | `VARCHAR(64)` | No | Warehouse IANA time-zone identifier. |
| `version` | `INTEGER` | No | Optimistic concurrency counter, initialized to 1 by the application. |
| `created_at` | `DATETIME` | No | Creation/event timestamp. DB default: `now()`. |
| `updated_at` | `DATETIME` | No | Last update timestamp. DB default: `now()`. |

**PK:** `id`. **UQ:** (`code`). **Explicit indexes:** `uq_locations_code_ci` (`lower(code)`), PostgreSQL-only unique expression index.

#### `sku_locks`

One persistent lock row for each SKU touched by serialized operations. It holds no stock or lock flag; the transaction acquires a row lock.

| Column | SQL type | Null? | Meaning |
| --- | --- | :---: | --- |
| `sku_id` | `INTEGER` | No | SKU identifier and primary key for its serialization row. |

**PK:** `sku_id`. **FK:** `sku_id` → `skus.id` (CASCADE). **Explicit indexes:** none.

### Inventory and inbound

#### `inventory_balances`

Current physical quantity per SKU and warehouse. This is not ATP or total future stock.

| Column | SQL type | Null? | Meaning |
| --- | --- | :---: | --- |
| `id` | `INTEGER` | No | Internal row identifier, generated by the database. |
| `sku_id` | `INTEGER` | No | Linked catalog product. |
| `location_id` | `INTEGER` | No | Linked warehouse. |
| `on_hand_qty` | `INTEGER` | No | Current physical stock; independent of planning allocations. |
| `version` | `INTEGER` | No | Balance revision; adjustment requests use 0 for an absent initial balance. |
| `updated_at` | `DATETIME` | No | Last update timestamp. DB default: `now()`. |

**PK:** `id`. **FK:** `location_id` → `locations.id` (CASCADE), `sku_id` → `skus.id` (CASCADE). **UQ:** `uq_balance_sku_loc` (`sku_id`, `location_id`). **Explicit indexes:** `idx_balance_loc` (`location_id`); `idx_balance_sku` (`sku_id`).

#### `inventory_transactions`

Signed physical movement ledger. References to the triggering business record are logical and may be absent.

| Column | SQL type | Null? | Meaning |
| --- | --- | :---: | --- |
| `id` | `INTEGER` | No | Internal row identifier, generated by the database. |
| `sku_id` | `INTEGER` | No | Linked catalog product. |
| `location_id` | `INTEGER` | No | Linked warehouse. |
| `delta_qty` | `INTEGER` | No | Signed quantity added to or removed from physical stock. |
| `balance_after` | `INTEGER` | No | Physical post-movement balance recorded with the movement. |
| `tx_type` | `ENUM(inventory_tx_type)` | No | Movement classification. |
| `reference_type` | `VARCHAR(64)` | Yes | Optional kind of originating record (logical reference). |
| `reference_id` | `INTEGER` | Yes | Optional identifier interpreted using reference_type; not an FK. |
| `reason` | `VARCHAR(500)` | No | Explanation for the operation. |
| `actor` | `VARCHAR(128)` | No | Recorded actor identifier; not a user-table FK. |
| `created_at` | `DATETIME` | No | Creation/event timestamp. DB default: `now()`. |

**PK:** `id`. **FK:** `location_id` → `locations.id`, `sku_id` → `skus.id`. **Explicit indexes:** `idx_inv_tx_sku_loc_time` (`sku_id`, `location_id`, `created_at`).

#### `receipts`

Inbound supply for one SKU and warehouse, whether entered directly or linked from a purchase-order line.

| Column | SQL type | Null? | Meaning |
| --- | --- | :---: | --- |
| `id` | `INTEGER` | No | Internal row identifier, generated by the database. |
| `receipt_code` | `VARCHAR(64)` | No | Stable business receipt identifier. |
| `sku_id` | `INTEGER` | No | Linked catalog product. |
| `location_id` | `INTEGER` | No | Linked warehouse. |
| `quantity` | `INTEGER` | No | Total inbound quantity for the receipt. |
| `expected_arrival_time` | `DATETIME` | No | Current expected arrival. |
| `original_expected_arrival_time` | `DATETIME` | No | Initial expected arrival retained for delay comparisons. |
| `status` | `ENUM(receipt_status)` | No | Inbound lifecycle state; partial posting does not add a new receipt status. |
| `received_at` | `DATETIME` | Yes | Final receiving timestamp when set. |
| `canceled_at` | `DATETIME` | Yes | Cancellation timestamp, if canceled. |
| `version` | `INTEGER` | No | Optimistic concurrency counter, initialized to 1 by the application. |
| `created_at` | `DATETIME` | No | Creation/event timestamp. DB default: `now()`. |
| `updated_at` | `DATETIME` | No | Last update timestamp. DB default: `now()`. |
| `received_qty` | `INTEGER` | No | Cumulative physically posted units. DB default: `0`. |

**PK:** `id`. **FK:** `location_id` → `locations.id`, `sku_id` → `skus.id`. **UQ:** (`receipt_code`). **Explicit indexes:** `idx_receipts_eta` (`expected_arrival_time`); `idx_receipts_sku_status_eta` (`sku_id`, `status`, `expected_arrival_time`); `uq_receipts_code_ci` (`lower(receipt_code)`), PostgreSQL-only unique expression index.

#### `receipt_events`

Receipt-specific physical posting records. A receipt can have multiple partial posting events before its final receipt event.

| Column | SQL type | Null? | Meaning |
| --- | --- | :---: | --- |
| `id` | `INTEGER` | No | Internal row identifier, generated by the database. |
| `receipt_id` | `INTEGER` | No | Linked receipt. |
| `event_type` | `VARCHAR(32)` | No | Event label (RECEIVED or version-specific PARTIAL label for physical credits). |
| `quantity_received` | `INTEGER` | No | Units credited by this event, not the cumulative total. |
| `actor` | `VARCHAR(128)` | No | Recorded actor identifier; not a user-table FK. |
| `created_at` | `DATETIME` | No | Creation/event timestamp. DB default: `now()`. |

**PK:** `id`. **FK:** `receipt_id` → `receipts.id` (CASCADE). **UQ:** `uq_receipt_event` (`receipt_id`, `event_type`). **Explicit indexes:** none.

### Orders, planning, and fulfillment

#### `orders`

Customer demand header, workflow state and optimistic version.

| Column | SQL type | Null? | Meaning |
| --- | --- | :---: | --- |
| `id` | `INTEGER` | No | Internal row identifier, generated by the database. |
| `order_number` | `VARCHAR(64)` | No | Customer-facing order identifier used by navigation. |
| `customer_name` | `VARCHAR(255)` | No | Display name/search field for the customer. |
| `priority` | `ENUM(order_priority)` | No | Priority used when sequencing demand. |
| `status` | `ENUM(order_status)` | No | Order fulfillment lifecycle state. |
| `requested_ship_date` | `DATE` | Yes | Optional requested business calendar date. |
| `preferred_location_id` | `INTEGER` | Yes | Optional preferred warehouse. |
| `confirmed_at` | `DATETIME` | Yes | Confirmation timestamp used for deterministic prioritization. |
| `canceled_at` | `DATETIME` | Yes | Order cancellation timestamp. |
| `cancel_reason` | `VARCHAR(500)` | Yes | Provided rationale for canceling. |
| `version` | `INTEGER` | No | Optimistic concurrency counter, initialized to 1 by the application. |
| `created_at` | `DATETIME` | No | Creation/event timestamp. DB default: `now()`. |
| `updated_at` | `DATETIME` | No | Last update timestamp. DB default: `now()`. |

**PK:** `id`. **FK:** `preferred_location_id` → `locations.id`. **UQ:** (`order_number`). **Explicit indexes:** `idx_orders_created` (`created_at`); `idx_orders_customer` (`customer_name`); `idx_orders_status_priority` (`status`, `priority`, `confirmed_at`); `uq_orders_number_ci` (`lower(order_number)`), PostgreSQL-only unique expression index.

#### `order_lines`

SKU-level demanded and shipped quantities, optional warehouse preference and manual promise overrides.

| Column | SQL type | Null? | Meaning |
| --- | --- | :---: | --- |
| `id` | `INTEGER` | No | Internal row identifier, generated by the database. |
| `order_id` | `INTEGER` | No | Linked customer order. |
| `sku_id` | `INTEGER` | No | Linked catalog product. |
| `requested_qty` | `INTEGER` | No | Units ordered on this line. |
| `shipped_qty` | `INTEGER` | No | Units physically dispatched so far. |
| `preferred_location_id` | `INTEGER` | Yes | Optional preferred warehouse. |
| `manual_promised_date` | `DATE` | Yes | Explicit planner-approved calendar override. |
| `manual_override_reason` | `VARCHAR(500)` | Yes | Reason recorded for the promise override. |
| `canceled_at` | `DATETIME` | Yes | Line cancellation timestamp. |
| `created_at` | `DATETIME` | No | Creation/event timestamp. DB default: `now()`. |
| `updated_at` | `DATETIME` | No | Last update timestamp. DB default: `now()`. |

**PK:** `id`. **FK:** `order_id` → `orders.id` (CASCADE), `preferred_location_id` → `locations.id`, `sku_id` → `skus.id`. **Explicit indexes:** `idx_order_lines_order` (`order_id`); `idx_order_lines_sku` (`sku_id`).

#### `allocations`

Reservations against stock on hand or the still-open part of a future receipt. Rebuilt by the planner, not a physical movement history.

| Column | SQL type | Null? | Meaning |
| --- | --- | :---: | --- |
| `id` | `INTEGER` | No | Internal row identifier, generated by the database. |
| `order_id` | `INTEGER` | No | Linked customer order. |
| `order_line_id` | `INTEGER` | No | Linked demand line. |
| `sku_id` | `INTEGER` | No | Linked catalog product. |
| `location_id` | `INTEGER` | No | Linked warehouse. |
| `source_type` | `ENUM(alloc_source_type)` | No | Physical on-hand or future receipt reservation source. |
| `receipt_id` | `INTEGER` | Yes | Source receipt for a RECEIPT allocation; absent for ON_HAND. |
| `qty` | `INTEGER` | No | Units reserved from this source. |
| `available_date` | `DATE` | No | Date this reserved supply can support fulfillment. |

**PK:** `id`. **FK:** `location_id` → `locations.id`, `order_id` → `orders.id` (CASCADE), `order_line_id` → `order_lines.id` (CASCADE), `receipt_id` → `receipts.id`, `sku_id` → `skus.id`. **Explicit indexes:** `idx_alloc_line` (`order_line_id`); `idx_alloc_receipt` (`receipt_id`); `idx_alloc_sku` (`sku_id`).

#### `line_plans`

Latest computed planning summary, at most one row per order line.

| Column | SQL type | Null? | Meaning |
| --- | --- | :---: | --- |
| `id` | `INTEGER` | No | Internal row identifier, generated by the database. |
| `order_id` | `INTEGER` | No | Linked customer order. |
| `order_line_id` | `INTEGER` | No | Linked demand line. |
| `sku_id` | `INTEGER` | No | Linked catalog product. |
| `planned_location_id` | `INTEGER` | Yes | Selected warehouse if a plan has one. |
| `allocated_qty` | `INTEGER` | No | Units covered by current reservations. |
| `backordered_qty` | `INTEGER` | No | Demand not covered by eligible supply. |
| `promised_ship_date` | `DATE` | Yes | Computed or overridden promise date, when available. |
| `promise_reason` | `VARCHAR(500)` | No | Recorded explanation of the plan. |
| `computed_at` | `DATETIME` | No | When the plan was calculated. |

**PK:** `id`. **FK:** `order_id` → `orders.id` (CASCADE), `order_line_id` → `order_lines.id` (CASCADE), `planned_location_id` → `locations.id`, `sku_id` → `skus.id`. **UQ:** (`order_line_id`). **Explicit indexes:** `idx_line_plans_promised` (`promised_ship_date`); `idx_line_plans_sku` (`sku_id`).

#### `shipments`

Physical shipment history per order line and dispatch warehouse. SKU comes from the linked order line; reasons and richer before/after details are recorded in audit.

| Column | SQL type | Null? | Meaning |
| --- | --- | :---: | --- |
| `id` | `INTEGER` | No | Internal row identifier, generated by the database. |
| `order_id` | `INTEGER` | No | Linked customer order. |
| `order_line_id` | `INTEGER` | No | Linked demand line. |
| `location_id` | `INTEGER` | No | Warehouse that actually dispatched the units. |
| `qty` | `INTEGER` | No | Units physically shipped in this row. |
| `shipped_at` | `DATETIME` | No | Actual dispatch timestamp. |
| `actor` | `VARCHAR(128)` | No | Recorded actor identifier; not a user-table FK. |

**PK:** `id`. **FK:** `location_id` → `locations.id`, `order_id` → `orders.id` (CASCADE), `order_line_id` → `order_lines.id` (CASCADE). **Explicit indexes:** `idx_shipments_order` (`order_id`).

#### `order_exceptions`

Materialized operational risks. The same type updates the existing line/type record, rather than creating duplicates.

| Column | SQL type | Null? | Meaning |
| --- | --- | :---: | --- |
| `id` | `INTEGER` | No | Internal row identifier, generated by the database. |
| `order_id` | `INTEGER` | No | Linked customer order. |
| `order_line_id` | `INTEGER` | No | Linked demand line. |
| `sku_id` | `INTEGER` | No | Linked catalog product. |
| `exception_type` | `ENUM(exception_type)` | No | Kind of derived fulfillment risk. |
| `severity` | `ENUM(exception_severity)` | No | Severity bucket. |
| `risk_score` | `INTEGER` | No | Application-calculated risk score. |
| `message` | `VARCHAR(500)` | No | Human-readable issue text. |
| `first_detected_at` | `DATETIME` | No | First detection of the line/type problem. |
| `resolved_at` | `DATETIME` | Yes | Resolution time; null means open. |

**PK:** `id`. **FK:** `order_id` → `orders.id` (CASCADE), `order_line_id` → `order_lines.id` (CASCADE), `sku_id` → `skus.id`. **UQ:** `uq_exc_line_type` (`order_line_id`, `exception_type`). **Explicit indexes:** `idx_exc_order` (`order_id`); `idx_exc_sku` (`sku_id`); `idx_exc_type_risk` (`exception_type`, `risk_score`).

#### `order_communications`

Persisted user-saved customer messages associated with an order. Saving does not send a message.

| Column | SQL type | Null? | Meaning |
| --- | --- | :---: | --- |
| `id` | `INTEGER` | No | Internal row identifier, generated by the database. |
| `order_id` | `INTEGER` | No | Linked customer order. |
| `message` | `VARCHAR(4000)` | No | Saved customer-facing text; drafts are not sent by the app. |
| `created_by` | `VARCHAR(128)` | No | Actor responsible for creating this record. |
| `created_at` | `DATETIME` | No | Creation/event timestamp. |

**PK:** `id`. **FK:** `order_id` → `orders.id` (CASCADE). **Explicit indexes:** `ix_order_communications_order_id` (`order_id`).

### Procurement

#### `suppliers`

Supplier directory with optional contact details and versioned edits.

| Column | SQL type | Null? | Meaning |
| --- | --- | :---: | --- |
| `id` | `INTEGER` | No | Internal row identifier, generated by the database. |
| `code` | `VARCHAR(64)` | No | Unique supplier business code. |
| `name` | `VARCHAR(255)` | No | Display name. |
| `contact_email` | `VARCHAR(255)` | Yes | Optional supplier contact email. |
| `contact_phone` | `VARCHAR(64)` | Yes | Optional supplier contact phone. |
| `version` | `INTEGER` | No | Optimistic concurrency counter, initialized to 1 by the application. |
| `created_at` | `DATETIME` | No | Creation/event timestamp. |
| `updated_at` | `DATETIME` | No | Last update timestamp. |

**PK:** `id`. **UQ:** (`code`). **Explicit indexes:** none.

#### `supplier_skus`

Supplier-to-SKU association with the supplier-specific lead time.

| Column | SQL type | Null? | Meaning |
| --- | --- | :---: | --- |
| `id` | `INTEGER` | No | Internal row identifier, generated by the database. |
| `supplier_id` | `INTEGER` | No | Linked supplier. |
| `sku_id` | `INTEGER` | No | Linked catalog product. |
| `lead_time_days` | `INTEGER` | No | Supplier lead time for this SKU, in days. |

**PK:** `id`. **FK:** `sku_id` → `skus.id`, `supplier_id` → `suppliers.id` (CASCADE). **UQ:** `uq_supplier_sku` (`supplier_id`, `sku_id`). **Explicit indexes:** `ix_supplier_skus_sku_id` (`sku_id`); `ix_supplier_skus_supplier_id` (`supplier_id`).

#### `purchase_orders`

Versioned supplier purchase order and its lifecycle; cancellation can close the remainder while retaining posted receipts.

| Column | SQL type | Null? | Meaning |
| --- | --- | :---: | --- |
| `id` | `INTEGER` | No | Internal row identifier, generated by the database. |
| `po_number` | `VARCHAR(64)` | No | Unique business PO identifier. |
| `supplier_id` | `INTEGER` | No | Linked supplier. |
| `status` | `ENUM(purchaseorderstatus)` | No | Supplier and receiving workflow state. |
| `notes` | `VARCHAR(500)` | Yes | Optional buyer notes. |
| `version` | `INTEGER` | No | Optimistic concurrency counter, initialized to 1 by the application. |
| `created_at` | `DATETIME` | No | Creation/event timestamp. |
| `updated_at` | `DATETIME` | No | Last update timestamp. |
| `cancellation_reason` | `VARCHAR(500)` | Yes | Reason when the PO is canceled under the current workflow. |

**PK:** `id`. **FK:** `supplier_id` → `suppliers.id`. **UQ:** (`po_number`). **Explicit indexes:** `ix_purchase_orders_status` (`status`); `ix_purchase_orders_supplier_id` (`supplier_id`).

#### `purchase_order_lines`

Per-item requested, supplier-confirmed, and physically received quantities, warehouse, and optional inbound receipt link.

| Column | SQL type | Null? | Meaning |
| --- | --- | :---: | --- |
| `id` | `INTEGER` | No | Internal row identifier, generated by the database. |
| `purchase_order_id` | `INTEGER` | No | Linked purchase order. |
| `sku_id` | `INTEGER` | No | Linked catalog product. |
| `location_id` | `INTEGER` | No | Linked warehouse. |
| `ordered_qty` | `INTEGER` | No | Originally ordered quantity, kept separate from supplier confirmation. |
| `received_qty` | `INTEGER` | No | PO line cumulative received quantity reconciled with physical receipt evidence. |
| `expected_arrival_time` | `DATETIME` | No | Line ETA; linked receipt ETA is used for effective arrival. |
| `receipt_id` | `INTEGER` | Yes | Optional associated inbound receipt. Index is non-unique; ambiguous links are rejected by the service. |
| `confirmed_qty` | `INTEGER` | Yes | Supplier-confirmed quantity when available. |

**PK:** `id`. **FK:** `location_id` → `locations.id`, `purchase_order_id` → `purchase_orders.id` (CASCADE), `receipt_id` → `receipts.id`, `sku_id` → `skus.id`. **Explicit indexes:** `ix_purchase_order_lines_location_id` (`location_id`); `ix_purchase_order_lines_purchase_order_id` (`purchase_order_id`); `ix_purchase_order_lines_receipt_id` (`receipt_id`); `ix_purchase_order_lines_sku_id` (`sku_id`).

### Audit, AI, replay, and reviewer sessions

#### `audit_log`

Business action history and optional structured before/after snapshots. Entity type plus ID is polymorphic, not a database foreign key.

| Column | SQL type | Null? | Meaning |
| --- | --- | :---: | --- |
| `id` | `INTEGER` | No | Internal row identifier, generated by the database. |
| `request_id` | `VARCHAR(64)` | No | Request correlation ID (system events can use a system marker). |
| `actor` | `VARCHAR(128)` | No | Recorded actor identifier; not a user-table FK. |
| `role` | `VARCHAR(32)` | No | Recorded application role label. |
| `action` | `VARCHAR(128)` | No | Named audited business action. |
| `entity_type` | `VARCHAR(64)` | No | Kind of entity affected. |
| `entity_id` | `INTEGER` | No | Business action record ID, interpreted using entity_type; not an FK. |
| `before_json` | `JSON` | Yes | Optional previous state or relevant facts. |
| `after_json` | `JSON` | Yes | Optional resulting state or relevant facts. |
| `reason` | `VARCHAR(500)` | Yes | Explanation for the operation. |
| `created_at` | `DATETIME` | No | Creation/event timestamp. DB default: `now()`. |

**PK:** `id`. **Explicit indexes:** `idx_audit_created` (`created_at`); `idx_audit_entity` (`entity_type`, `entity_id`).

#### `ai_interactions`

Legacy AI interaction trace for Planning Studio and exception summaries. Provider/model, prompt version, decision, latency and result are kept separately from operational orders.

| Column | SQL type | Null? | Meaning |
| --- | --- | :---: | --- |
| `id` | `INTEGER` | No | Internal row identifier, generated by the database. |
| `feature` | `ENUM(ai_feature)` | No | Legacy persisted feature category. |
| `provider` | `VARCHAR(64)` | No | AI provider identifier. |
| `model` | `VARCHAR(128)` | No | Provider model identifier. |
| `prompt_version` | `VARCHAR(32)` | No | Version tag for the AI prompt contract. |
| `input_text` | `TEXT` | No | Recorded input text. |
| `raw_output` | `TEXT` | Yes | Optional raw provider result. |
| `parsed_output` | `JSON` | Yes | Optional parsed structured result. |
| `decision` | `ENUM(ai_decision)` | No | Human or workflow disposition of this interaction. |
| `latency_ms` | `INTEGER` | No | Provider latency in milliseconds. |
| `error` | `TEXT` | Yes | Diagnostic error detail, when recorded. |
| `actor` | `VARCHAR(128)` | No | Recorded actor identifier; not a user-table FK. |
| `created_at` | `DATETIME` | No | Creation/event timestamp. DB default: `now()`. |

**PK:** `id`. **Explicit indexes:** none.

#### `ai_proposals`

Review/preview/decision records for an AI planner proposal. A pending proposal is not an executed operational change.

| Column | SQL type | Null? | Meaning |
| --- | --- | :---: | --- |
| `id` | `INTEGER` | No | Internal row identifier, generated by the database. |
| `interaction_id` | `INTEGER` | No | AI interaction that produced the proposal. |
| `status` | `ENUM(ai_proposal_status)` | No | Proposal lifecycle. |
| `actions` | `JSON` | No | Structured proposed operations. |
| `selected_indices` | `JSON` | No | Selected entries in the suggested action array. |
| `entity_versions` | `JSON` | No | Related entity/version snapshot used for stale-preview checks. |
| `preview` | `JSON` | No | Stored structured preview. |
| `created_by` | `VARCHAR(128)` | No | Actor responsible for creating this record. |
| `created_at` | `DATETIME` | No | Creation/event timestamp. DB default: `now()`. |
| `decided_by` | `VARCHAR(128)` | Yes | Actor who decided, if applicable. |
| `decided_at` | `DATETIME` | Yes | Decision timestamp, if applicable. |

**PK:** `id`. **FK:** `interaction_id` → `ai_interactions.id` (CASCADE). **Explicit indexes:** none.

#### `supervisor_report_audit`

Separate append-only private AI warehouse report history. It is not stored as a new feature value in the legacy AI interaction enum.

| Column | SQL type | Null? | Meaning |
| --- | --- | :---: | --- |
| `id` | `INTEGER` | No | Internal row identifier, generated by the database. |
| `provider` | `VARCHAR(64)` | No | AI provider identifier. |
| `model` | `VARCHAR(128)` | No | Provider model identifier. |
| `prompt_version` | `VARCHAR(32)` | No | Version tag for the AI prompt contract. |
| `input_facts` | `JSON` | No | Structured deterministic report facts given to the report generator. |
| `parsed_output` | `JSON` | No | Stored parsed report result or failure representation. |
| `latency_ms` | `INTEGER` | No | Provider latency in milliseconds. |
| `error` | `TEXT` | Yes | Diagnostic error detail, when recorded. |
| `actor` | `VARCHAR(128)` | No | Recorded actor identifier; not a user-table FK. |
| `created_at` | `DATETIME` | No | Creation/event timestamp. DB default: `now()`. |

**PK:** `id`. **Explicit indexes:** none.

#### `idempotency_keys`

Saved mutation result associated with a request fingerprint and an endpoint-specific idempotency key.

| Column | SQL type | Null? | Meaning |
| --- | --- | :---: | --- |
| `id` | `INTEGER` | No | Internal row identifier, generated by the database. |
| `idempotency_key` | `VARCHAR(128)` | No | Caller-supplied replay key within this endpoint identity. |
| `endpoint` | `VARCHAR(255)` | No | Endpoint identity, including the HTTP method where wrapped. |
| `request_hash` | `VARCHAR(64)` | No | Fingerprint of the request payload. |
| `status_code` | `INTEGER` | No | Persisted HTTP response code. |
| `response_body` | `JSON` | No | Persisted structured response to replay. |
| `created_at` | `DATETIME` | No | Creation/event timestamp. DB default: `now()`. |

**PK:** `id`. **UQ:** `uq_idem_key_endpoint` (`idempotency_key`, `endpoint`). **Explicit indexes:** `uq_idempotency_key_endpoint_ci` (`lower(idempotency_key)`, `lower(endpoint)`), PostgreSQL-only unique expression index.

#### `reviewer_sessions`

Private server-side browser sign-in storage: digest, application role and fixed expiry only. No passwords, provider credentials or raw cookies are stored here.

| Column | SQL type | Null? | Meaning |
| --- | --- | :---: | --- |
| `token_digest` | `VARCHAR(64)` | No | SHA-256 hex digest of the opaque cookie token; primary key. |
| `role` | `VARCHAR(16)` | No | Supervisor, Planner, or Support role label; VARCHAR with application validation. |
| `expires_at` | `DATETIME` | No | Fixed UTC expiry; authoritative for session validation. |

**PK:** `token_digest`. **Explicit indexes:** `ix_reviewer_sessions_expires_at` (`expires_at`).

### Persisted enum values

| Database enum | Allowed values |
| --- | --- |
| `inventory_tx_type` | `ADJUSTMENT`, `RECEIPT`, `SHIPMENT` |
| `receipt_status` | `PLANNED`, `IN_TRANSIT`, `RECEIVED`, `CANCELED` |
| `order_priority` | `HIGH`, `MED`, `LOW` |
| `order_status` | `DRAFT`, `CONFIRMED`, `FULFILLING`, `PARTIALLY_SHIPPED`, `SHIPPED`, `CANCELED` |
| `alloc_source_type` | `ON_HAND`, `RECEIPT` |
| `exception_type` | `LATE_PROMISE`, `BACKORDER`, `DELAYED_RECEIPT`, `CANCELED_RECEIPT`, `HIGH_PRIORITY_SHORTAGE` |
| `exception_severity` | `CRITICAL`, `HIGH`, `MEDIUM`, `LOW` |
| `purchaseorderstatus` | `DRAFT`, `APPROVED`, `ORDERED`, `SUPPLIER_CONFIRMED`, `IN_TRANSIT`, `PARTIALLY_RECEIVED`, `RECEIVED`, `CANCELED` |
| `ai_feature` | `PLANNER_NOTE`, `EXCEPTION_SUMMARY` |
| `ai_decision` | `PENDING`, `APPROVED`, `EDITED`, `REJECTED`, `NOT_APPLICABLE` |
| `ai_proposal_status` | `PENDING`, `APPLIED`, `REJECTED` |

A partially received inbound receipt remains `IN_TRANSIT` until all confirmed units are posted; its received quantity, events and ledger show its progress. The PO has a distinct `PARTIALLY_RECEIVED` status. Leftover cancellation closes the open amount without undoing an already posted event. API convenience fields such as `remaining_qty`, receipt `purchase_order_id`, and effective PO ETA are derived values, not extra database columns.

### Integrity and migration strategy

- Operational state changes keep inventory balance, signed ledger entry, applicable receipt/shipment record and audit event consistent in a transaction. Quantity bounds and state-transition rules are enforced in the service layer; the schema does not invent CHECK constraints for these business rules. The version supplied on an update prevents silently overwriting a more recent state.
- Allocations and line plans are recomputed reservations, not a second ledger. The schema separates physical movements, future supply, and demand; a partial receipt moves only its delivered delta onto on-hand and leaves only the unposted amount in future supply.
- Receipt event uniqueness is scoped to receipt and event label; the final `RECEIVED` label is distinct from partial event labels. The PO line’s receipt index is not a unique foreign key; service-side validation refuses ambiguous links instead of double-crediting stock. One current plan per order line and one exception of a given type per line are database uniqueness rules.
- The movement ledger’s `reference_type`/`reference_id` and the audit log’s `entity_type`/`entity_id` preserve business context without polymorphic FK constraints. There is no application user table: the in-application roles are authenticated separately, and actor fields retain labels.
- Apply Alembic with an authorized migration identity. The PostgreSQL case-insensitivity revision adds unique `lower(...)` indexes for SKU, location, receipt and order codes and the idempotency key/endpoint pair; these supplement plain constraints, not every text identifier. Use a case-insensitive MySQL collation as documented in setup. Legacy warehouse localization validates exact synthetic identities online and renames in place, retaining IDs and history.
- The procurement revision `b64d9c201f8e` added received/confirmed state and cancellation reason without replaying physical stock. Fully received legacy receipt rows are backfilled; linked legacy PO metadata that disagrees with stock evidence requires separately reviewed, evidence-based reconciliation. Its downgrade is deliberately blocked because it would discard partial-receiving state.
- The reviewer revision `75b1f0e419c2` adds only the hashed session table and expiry index. PostgreSQL enables RLS and revokes public access; the reviewed runtime grants adds only the API runtime’s required select/insert/delete permissions and policy, not an update grant. Database-unavailable requests fail closed. Downgrading this auth-only revision removes the session table and signs users out without modifying business rows. Cookies from the former in-memory implementation need a new sign-in after the change.
- Keep deployment migrations and original/expanded demo seed operations separate. The local seeder checks its target and requires a successful native backup before resetting a populated demo schema; application migrations must not reset production data. Verify revisions, permissions, backups and restore paths before any authorized deployment.

## 11. API Architecture and Documentation

All application endpoints are versioned under **`/api/v1`**. The tables show paths relative to that prefix. See the running backend’s [Swagger UI](http://127.0.0.1:8000/docs), [ReDoc](http://127.0.0.1:8000/redoc) or [OpenAPI schema](http://127.0.0.1:8000/openapi.json) for complete nested field types and schema constraints. The catalogue below covers all 73 registered application operations at this revision. An asterisk marks a required field or query parameter; braces in paths mark required path parameters. `[]` means an array.

| Access | Meaning |
| --- | --- |
| Public | No authentication; applies to the health probe. |
| Demo read | A signed-in role, or anonymous access when the server explicitly enables `PUBLIC_DEMO_READ_ONLY` on synthetic data. An expired cookie or invalid supplied credential is not treated as anonymous. |
| Signed in | Support, Planner or Supervisor via the reviewer session cookie or an accepted bearer credential. |
| Planner+ | Planner or Supervisor; Supervisor keeps its own identity in audit logs. |
| Supervisor | Supervisor only. |
| Reviewer password / Trusted origin | Sign-in uses the selected role’s password in `Authorization: Bearer …` and an allowed browser `Origin`, not a JSON body. Sign-out checks the origin and clears/revokes the session. A successful sign-in issues an HttpOnly cookie. Cookie-authenticated mutations also check the origin. |
| Communication writer | Support, Planner or Supervisor in local mode; Planner or Supervisor in hosted mode. |

Lists with `page` are one-based; their `page_size` is capped at 100. Orders return `{items,total,page,page_size}`, the outbound queue returns `{summary,orders,total,page,page_size}`, and shipment history returns `{shipments,total,page,page_size}`. Exceptions, audit logs, proposals and interactions return arrays for the requested page; do not expect totals in these arrays. Supervisor issue pagination uses the separate `issue_page` fields. Filter and sort only on the fields declared for each route. Use ISO calendar dates and timezone-aware RFC 3339 instants for timestamp inputs; shipment-history dates use IST. Date ranges, enum values, quantities and referenced IDs are validated by the relevant schema and service. For numeric-looking business order numbers use `/orders/by-number?number=…` to avoid ambiguity with a legacy numeric database ID.

On rows marked **Required**, supply an `Idempotency-Key` for each new intent and reuse that key with the identical payload when retrying the same operation. A successful replay returns the stored status and JSON; changing the payload for the same replay scope gives 422. Missing/blank required keys give 400. Some operations further scope keys by actor. A version shown in the table is the last observed integer version of the affected resource; refresh after 409 before starting a new operation. Not every write has both protections: e.g. order-line PATCH and DELETE use versions, not replay keys; draft-message and shortage generation do not advertise replay keys.

**Error and validation contract.** Successful responses are 200, 201 or 204 as shown. Authorization errors are 401 for missing, invalid or expired authentication and 403 for an insufficient role or rejected origin; 404 denotes a missing resource. Duplicate unique identifiers, invalid lifecycle transitions and stale versions can produce 409. Invalid payload types, ranges, references or business inputs may return 422. Domain errors use `{error:{code,message,details,request_id}}`; FastAPI request validation can instead use `detail`, so clients must not assume a single error shape. Where rate limiting applies, 429 includes `Retry-After`; honor it. Upstream AI trouble may use deterministic fallback rather than returning an error; service failures can yield 502/503. Health returns 503 if its DB probe fails. Use `X-Request-ID` for correlation.


#### Health

| Method and path | Purpose | Access | Query | JSON body | Success response | Replay key |
| --- | --- | --- | --- | --- | --- | --- |
| `GET /health` | Health Check | Public | — | — | 200 {status, db, environment, ai_provider} | — |

#### Authentication and sessions

| Method and path | Purpose | Access | Query | JSON body | Success response | Replay key |
| --- | --- | --- | --- | --- | --- | --- |
| `GET /me` | Get Me | Demo read | — | — | 200 ReviewerResponse | — |
| `POST /reviewer-session` | Sign In | Reviewer password | role | — | 200 ReviewerResponse | — |
| `DELETE /reviewer-session` | Sign Out | Trusted origin | — | — | 204 no body | — |

#### Dashboard

| Method and path | Purpose | Access | Query | JSON body | Success response | Replay key |
| --- | --- | --- | --- | --- | --- | --- |
| `GET /dashboard/counts` | Get Counts | Demo read | — | — | 200 DashboardCounts | — |

#### SKUs

| Method and path | Purpose | Access | Query | JSON body | Success response | Replay key |
| --- | --- | --- | --- | --- | --- | --- |
| `GET /skus` | List Skus | Demo read | — | — | 200 SkuResponse[] | — |
| `POST /skus` | Create Sku | Planner+ | — | SkuCreate (sku_code*, name*, unit_of_measure, lead_time_days) | 201 SkuResponse | Required |
| `GET /skus/{sku_id}/timeline` | Get Timeline | Demo read | location_ids | — | 200 TimelineEvent[] | — |
| `GET /skus/{sku_id}` | Get Sku | Demo read | — | — | 200 SkuResponse | — |
| `PATCH /skus/{sku_id}` | Update Sku | Planner+ | — | SkuUpdate (name, unit_of_measure, lead_time_days, version*) | 200 SkuResponse | — |

#### Locations

| Method and path | Purpose | Access | Query | JSON body | Success response | Replay key |
| --- | --- | --- | --- | --- | --- | --- |
| `GET /locations` | List Locations | Demo read | — | — | 200 LocationResponse[] | — |
| `POST /locations` | Create Location | Planner+ | — | LocationCreate (code*, name*, timezone) | 201 LocationResponse | Required |
| `GET /locations/{location_id}` | Get Location | Demo read | — | — | 200 LocationResponse | — |
| `PATCH /locations/{location_id}` | Update Location | Planner+ | — | LocationUpdate (name, timezone, version*) | 200 LocationResponse | — |

#### Supply

| Method and path | Purpose | Access | Query | JSON body | Success response | Replay key |
| --- | --- | --- | --- | --- | --- | --- |
| `GET /atp` | Get Atp Buckets | Demo read | sku_id*, location_id* | — | 200 [{date, cumulative_atp}] | — |
| `GET /inventory` | List Inventory | Demo read | sku_id, location_id | — | 200 InventoryBalanceResponse[] | — |
| `POST /inventory/adjust` | Adjust Inventory | Planner+ | — | InventoryAdjustRequest (sku_id*, location_id*, delta_qty*, reason*, version*) | 200 InventoryBalanceResponse | Required |
| `GET /receipts` | List Receipts | Demo read | sku_id, status | — | 200 ReceiptResponse[] | — |
| `POST /receipts` | Create Receipt | Planner+ | — | ReceiptCreate (receipt_code*, sku_id*, location_id*, quantity*, expected_arrival_time*) | 201 ReceiptResponse | Required |
| `POST /receipts/bulk` | Bulk Create Receipts | Planner+ | — | ReceiptBulkCreate (receipts*) | 201 {created_ids} | Required |
| `GET /receipts/{receipt_id}` | Get Receipt | Demo read | — | — | 200 ReceiptResponse | — |
| `PATCH /receipts/{receipt_id}` | Update Receipt | Planner+ | — | ReceiptUpdate (expected_arrival_time, quantity, reason*, version*) | 200 ReceiptResponse | — |
| `POST /receipts/{receipt_id}/ship-in-transit` | Ship In Transit | Planner+ | — | ReceiptTransitionRequest (version*, reason) | 200 ReceiptResponse | Required |
| `POST /receipts/{receipt_id}/receive` | Receive Receipt | Planner+ | — | ReceiptReceiveRequest (version*, reason, quantity) | 200 ReceiptResponse | Required |
| `POST /receipts/{receipt_id}/cancel` | Cancel Receipt | Planner+ | — | ReceiptTransitionRequest (version*, reason) | 200 ReceiptResponse | Required |

#### Procurement

| Method and path | Purpose | Access | Query | JSON body | Success response | Replay key |
| --- | --- | --- | --- | --- | --- | --- |
| `GET /suppliers` | List Suppliers | Signed in | q | — | 200 SupplierResponse[] | — |
| `POST /suppliers` | Create Supplier | Planner+ | — | SupplierCreate (code*, name*, contact_email, contact_phone, skus) | 201 SupplierResponse | Required |
| `PATCH /suppliers/{supplier_id}` | Update Supplier | Planner+ | — | SupplierUpdate (version*, name, contact_email, contact_phone, skus) | 200 SupplierResponse | — |
| `GET /purchase-orders/next-number` | Get Next Po Number | Signed in | — | — | 200 {po_number} | — |
| `GET /purchase-orders` | List Purchase Orders | Signed in | status, q | — | 200 PurchaseOrderResponse[] | — |
| `POST /purchase-orders` | Create Purchase Order | Planner+ | — | PurchaseOrderCreate (po_number, supplier_id*, notes, lines*) | 201 PurchaseOrderResponse | Required |
| `POST /purchase-orders/{po_id}/approve` | Approve Po | Planner+ | — | PurchaseOrderTransitionRequest (version*, reason, confirmed_qty, expected_arrival_time, lines) | 200 PurchaseOrderResponse | Required |
| `POST /purchase-orders/{po_id}/order` | Order Po | Planner+ | — | PurchaseOrderTransitionRequest (version*, reason, confirmed_qty, expected_arrival_time, lines) | 200 PurchaseOrderResponse | Required |
| `POST /purchase-orders/{po_id}/confirm` | Confirm Po | Planner+ | — | PurchaseOrderTransitionRequest (version*, reason, confirmed_qty, expected_arrival_time, lines) | 200 PurchaseOrderResponse | Required |
| `POST /purchase-orders/{po_id}/cancel` | Cancel Po | Planner+ | — | PurchaseOrderTransitionRequest (version*, reason, confirmed_qty, expected_arrival_time, lines) | 200 PurchaseOrderResponse | Required |

#### Orders

| Method and path | Purpose | Access | Query | JSON body | Success response | Replay key |
| --- | --- | --- | --- | --- | --- | --- |
| `GET /orders` | List Orders | Demo read | q, status, priority, exception_type, date_field=created, date_from, date_to, sort=newest, page=1, page_size=20 | — | 200 OrderListResponse | — |
| `POST /orders` | Create Order | Planner+ | — | OrderCreate (order_number*, customer_name*, priority*, requested_ship_date, preferred_location_id, lines*) | 201 OrderDetailResponse | Required |
| `POST /orders/bulk` | Bulk Create Orders | Planner+ | — | OrderBulkCreate (orders*) | 201 {created_ids} | Required |
| `GET /orders/by-number` | Get Order By Number | Demo read | number* | — | 200 OrderDetailResponse | — |
| `GET /orders/{order_reference}` | Get Order | Demo read | — | — | 200 OrderDetailResponse | — |
| `PATCH /orders/{order_id}` | Update Order | Planner+ | — | OrderUpdate (version*, customer_name, priority, requested_ship_date, preferred_location_id) | 200 OrderDetailResponse | — |
| `POST /orders/{order_id}/confirm` | Confirm Order | Planner+ | — | OrderVersionRequest (version*) | 200 OrderDetailResponse | Required |
| `POST /orders/{order_id}/release` | Release Order | Planner+ | — | OrderVersionRequest (version*) | 200 OrderDetailResponse | Required |
| `POST /orders/{order_id}/ship` | Ship Order | Planner+ | — | OrderShipRequest (version*, lines) | 200 OrderDetailResponse | Required |
| `POST /orders/{order_id}/cancel` | Cancel Order | Planner+ | — | OrderCancelRequest (version*, reason*) | 200 OrderDetailResponse | Required |
| `POST /orders/{order_id}/lines` | Add Order Line | Planner+ | — | OrderLineAdd (version*, sku_id*, requested_qty*, preferred_location_id) | 201 OrderDetailResponse | Required |
| `PATCH /orders/{order_id}/lines/{line_id}` | Update Order Line | Planner+ | — | OrderLineUpdate (version*, requested_qty, preferred_location_id) | 200 OrderDetailResponse | — |
| `DELETE /orders/{order_id}/lines/{line_id}` | Delete Order Line | Planner+ | version* | — | 200 OrderDetailResponse | — |
| `GET /orders/{order_id}/lines/{line_id}/reassign-preview` | Preview Reassign Location | Signed in | location_id* | — | 200 before/after proposed fulfillment; no write | — |
| `GET /orders/{order_id}/communications` | List Order Communications | Signed in | — | — | 200 OrderCommunicationResponse[] | — |
| `POST /orders/{order_id}/communications` | Save Order Communication | Communication writer | — | OrderCommunicationCreate (message*) | 201 OrderCommunicationResponse | Required |

#### Outbound

| Method and path | Purpose | Access | Query | JSON body | Success response | Replay key |
| --- | --- | --- | --- | --- | --- | --- |
| `GET /outbound` | Outbound Queue | Demo read | q, location_id, sku_id, priority, readiness, progress, page=1, page_size=50 | — | 200 OutboundQueue | — |
| `GET /outbound/shipments` | Outbound Shipments | Signed in | q, location_id, sku_id, priority, progress, order_id, date_from, date_to, page=1, page_size=50 | — | 200 OutboundShipmentHistory | — |

#### Supervisor

| Method and path | Purpose | Access | Query | JSON body | Success response | Replay key |
| --- | --- | --- | --- | --- | --- | --- |
| `GET /supervisor/dashboard` | Get Supervisor Dashboard | Supervisor | location_id, sku_id, severity, min_risk, priority, date_from, date_to, issue_page=1, issue_page_size=50 | — | 200 JSON object | — |
| `POST /supervisor/reports` | Post Supervisor Report | Supervisor | — | SupervisorReportRequest (period, date_from, date_to, location_id) | 200 JSON | Required |

#### Exceptions, audit, and planner actions

| Method and path | Purpose | Access | Query | JSON body | Success response | Replay key |
| --- | --- | --- | --- | --- | --- | --- |
| `GET /exceptions/open-counts` | Open Exception Counts | Demo read | — | — | 200 OpenExceptionCounts | — |
| `GET /exceptions` | List Exceptions | Demo read | status=open, type, priority, exception_id, sku_id, location_id, page=1, page_size=20 | — | 200 ExceptionItemResponse[] | — |
| `GET /audit-logs` | List Audit Logs | Signed in | entity_type, entity_id, action, actor, role, sort=newest, page=1, page_size=20 | — | 200 AuditLogResponse[] | — |
| `POST /actions/expedite-receipt` | Expedite Receipt | Planner+ | — | ExpediteReceiptRequest (receipt_id*, receipt_version*, new_expected_arrival_time*, reason*) | 200 {receipt_id, version} | Required |
| `POST /actions/reassign-location` | Reassign Location | Planner+ | — | ReassignLocationRequest (order_id*, order_version*, line_id*, location_id*, reason*) | 200 {before, after, order_version} | Required |
| `POST /actions/override-promised-date` | Override Promised Date | Planner+ | — | OverridePromisedDateRequest (order_id*, order_version*, line_id*, promised_date*, reason*) | 200 {order_id, line_id, order_version} | Required |
| `POST /actions/split-shipment` | Split Shipment | Planner+ | — | SplitShipmentRequest (order_id*, order_version*, reason*) | 200 {order_id, status, version} | Required |

#### Forecasting

| Method and path | Purpose | Access | Query | JSON body | Success response | Replay key |
| --- | --- | --- | --- | --- | --- | --- |
| `GET /forecasting/demand` | Get Demand Forecast | Planner+ | sku_id*, location_id*, horizon_days=30 | — | 200 DemandForecastResponse | — |

#### AI planning and advisories

| Method and path | Purpose | Access | Query | JSON body | Success response | Replay key |
| --- | --- | --- | --- | --- | --- | --- |
| `POST /ai/proposals` | Post Proposal | Planner+ | — | PlannerNoteRequest (note*) | 201 AIProposalResponse | Required |
| `GET /ai/proposals` | List Proposals | Planner+ | page=1, page_size=20 | — | 200 AIProposalResponse[] | — |
| `GET /ai/proposals/{proposal_id}` | Get Proposal | Planner+ | — | — | 200 AIProposalResponse | — |
| `POST /ai/proposals/{proposal_id}/preview` | Post Proposal Preview | Planner+ | — | ProposalPreviewRequest (action_indices*) | 200 AIProposalResponse | Required |
| `POST /ai/proposals/{proposal_id}/confirm` | Post Proposal Confirm | Planner+ | — | ProposalConfirmRequest (action_indices*, preview_hash*) | 200 AIProposalResponse | Required |
| `POST /ai/proposals/{proposal_id}/reject` | Post Proposal Reject | Planner+ | — | — | 200 AIProposalResponse | Required |
| `POST /ai/orders/{order_id}/exception-summary` | Post Exception Summary | Signed in | — | — | 200 ExceptionSummaryResponse | Required |
| `GET /ai/interactions` | List Interactions | Planner+ | page=1, page_size=20 | — | 200 AIInteractionResponse[] | — |
| `POST /ai/orders/{order_id}/customer-message` | Generate Order Customer Message | Signed in | — | — | 200 CustomerMessageDraftResponse | — |
| `POST /ai/shortage-insights` | Get Shortage Insights | Signed in | sku_id | — | 200 ShortageInsightsResponse | — |

<!-- 73 operations across 60 paths -->

#### Common write and response details

- Order creation takes at least one line with a positive `requested_qty`; bulk order/receipt creation returns created IDs. Confirm, release, cancel and ship enforce lifecycle and version rules. Shipment cannot treat incoming supply as available physical stock.
- Receipt receive accepts optional positive `quantity`; omit it to receive the remaining amount. The response provides `received_qty` and `remaining_qty`. Purchase-order confirmation can include per-line confirmation details; subsequent linked receiving is handled by the receipt endpoint, not by another PO receive route.
- Inventory adjustment requires a nonzero signed delta, reason and current version; adjustments may not take on-hand below zero.
- Forecasting uses the supported horizons 7, 14, 30, 60 or 90 days. Insufficient eligible history is represented in the forecast response, not filled with fabricated demand.
- AI proposal confirmation requires the chosen action indices and the preview hash for that selection; preview is not execution. A Supervisor report returns the period, date range, timezone, generation timestamp, source/model, notice, KPI snapshot, inbound facts, evidence, recommendations and executive summary. Reads of an already-rendered report and client copy/print are not generation endpoints.

#### Representative requests and responses

Read filtered orders (omit auth only on an opted-in synthetic demo):

```bash
curl 'http://127.0.0.1:8000/api/v1/orders?status=CONFIRMED&priority=HIGH&page=1&page_size=20'
```

An empty match is a successful paginated response:

```json
{"items":[],"total":0,"page":1,"page_size":20}
```

Receive part of a receipt as Planner or Supervisor. Substitute the local credential, receipt ID and current version; the values here are illustrative. The key below identifies this one intent only.

```bash
curl -X POST 'http://127.0.0.1:8000/api/v1/receipts/42/receive' \
  -H "Authorization: Bearer ${DEMO_PLANNER_TOKEN}" \
  -H 'Idempotency-Key: demo-receipt-42-v3-receive-5' \
  -H 'Content-Type: application/json' \
  -d '{"version":3,"quantity":5,"reason":"Counted five units at receiving"}'
```

On success, the receipt object includes its identity, status, updated version, total received and remaining quantity. A stale resource version returns a conflict rather than a second inventory movement.

## 12. Business Rules and Mathematical Logic

The server is authoritative for quantities. Work in a single SKU and unit of measure unless a view deliberately displays counts across records; order-line status and physical stock answer different questions.

| Rule | Implemented calculation or behavior |
|---|---|
| Physical on-hand | `new balance = previous balance + receipt increments + signed adjustments − shipped quantity`. Negative resulting stock is rejected. Reserving or releasing an allocation is not a ledger movement. |
| Outstanding demand | `max(0, requested − shipped)` per line. Only active order states and noncanceled lines compete; a canceled remainder stops binding supply. |
| Allocation and backorder | Sum currently assigned on-hand and receipt bucket rows for the line. `backorder = outstanding − allocated`. Being fully allocated does not mean being ready to ship. |
| Reserved and unallocated physical stock | Only on-hand holds reserve physical inventory. Cap the usable reservation at physical stock; `unallocated = physical − physical reserved`. Planned inbound quantities are excluded from these two physical buckets. |
| Available-to-Promise (ATP) | For a SKU/warehouse/date, accumulate supply bucket residuals on or before that date after subtracting binding allocations against each source. Draft previews do not reduce ATP; a warehouse without eligible buckets has an empty series. |
| Dispatch readiness | Count `min(allocated on hand, remaining demand, remaining physical stock)` as each hold is evaluated in stable demand order. Ready equals outstanding → fully ready; strictly between zero and outstanding → partly ready; zero → waiting. Historical shipment progress is separate. |
| Fulfillment progress | Order detail shows `100 × total shipped / total requested`, rounded to one decimal; zero if the denominator is zero. This is a progress display, neither a warehouse service-level metric nor an ATP calculation. |
| Order ranking | High → Medium → Low; earlier confirmation precedes later confirmation, missing timestamps last; then order number, then line ID. Requested shipment date is used for promise comparison, not demand priority. Drafts follow binding demand in a draft preview. |
| Calculated and effective promise | If fully covered, a line's computed date is the last allocated bucket's availability day; shortage leaves it unset. An explicit manual date overrides the effective date for display and late-exception assessment without changing stock. The Outbound order-wide date exists only when each outstanding line has a date and is their maximum. |
| Risk | Base points: canceled receipt 40, backorder 30, late promise 25, delayed receipt 20, high-priority shortage 15. Priority adds 30 / 15 / 0. For backorder or late promise with a requested date, add 30 for no effective date, otherwise up to 30 days of positive lateness. Severity cutoffs: Critical ≥70, High ≥50, Medium ≥30, Low <30. |
| Procurement progress | Ordered quantity is the request; per-line confirmed quantity is the commitment. Each physical increment adds to received quantity and subtracts from open remainder. A fully received PO has all confirmed commitments received; positive but incomplete receipt progress is Partially Received. Cancellation sets open remainder to zero without reducing the received amount. |
| Warehouse aggregation | Inventory, inbound, outstanding/backordered quantities and movements in the Supervisor Dashboard are grouped by UOM, not converted between units. Demand uses an unambiguous assigned warehouse or explicit preference and can be unassigned. Ready orders are de-duplicated in the scoped headline; a warehouse comparison can count an order in multiple applicable warehouses. |
| Main Dashboard | Complete-dataset order counts by status and unresolved exceptions by type/severity; active subsets use the status rules above. Attention and activity lists are bounded independently of totals. |
| Demand forecasting | Booked SKU/warehouse demand is aggregated by completed warehouse-local calendar day over at most 365 days, beginning with the first qualifying observation. Require at least `max(28, horizon)` days and four demand days. See §5 for model selection, independent validation and the three predictor formulas. |
| Inventory forecasting and replenishment | Not implemented. A deterministic time-phased ATP series and manually entered POs are not projected inventory or automatic replenishment recommendations. |

**Worked example:** An order asks for 10 units. Four shipped; six remain. Two remaining units are allocated on hand, three on a future receipt, and one is backordered. Progress is 40%; five are allocated but only two are ready. There is no calculated complete line promise. Receiving the three inbound units does not itself ship them; the updated plan may move them into the physical-ready bucket. If the line is High priority, requested a specific date and has no effective promise, its backorder scores 90 (Critical).

**Procurement example:** A supplier confirms 20 units on a line. The first receipt increment of 7 raises physical stock by exactly 7 and leaves 13 inbound. Receiving the 13 later closes the line; canceling the remainder instead closes the 13 inbound without reversing any of the 7 already received. No action alone changes previously written ledger movements.

**Forecast example:** If all of the last 14 completed days have four booked units, the trailing-average method returns four units per future day, or 28 over seven days. Independent mean absolute error (MAE) is the mean of absolute differences between predicted and observed quantities on later holdout days. If those holdouts lack enough positive demand, no error estimate is shown, even when a demand forecast can be produced.

## 13. Concurrency, Determinism and Data Integrity

DeepFabric combines three distinct protections. **SKU-level serialization** prevents same-product supply and demand mutations from planning against conflicting inputs. **Optimistic versions** detect a command based on an older entity snapshot. **Idempotency** lets a client retry the same command without applying it twice. None substitutes for another: a new key with an obsolete version is stale, and acquiring a lock does not authorize it.

- **Transactions and row locking:** Writers acquire the affected SKU coordination rows, in ascending ID order for multi-SKU operations, before fresh locking reads and replanning. PO receive/cancel first protect the linked SKU scope so different receiving lines cannot overwrite the same PO progress. The versioned order, receipt, purchase or balance read under lock is compared with the submitted one. An illegal state or out-of-order operation is rejected, even if the client UI had offered it at an earlier point.
- **Atomic movement:** Balance, inventory ledger, relevant receipt/shipment history, audit and new planning state are committed together for a physical operation. A failure aborts the write; a failed partial shipment cannot leave its stock movement or preliminary release behind. Posted shipments/receipts are not undone by canceling future demand/supply alone.
- **Replay behavior:** A key is bound to an endpoint and normalized request hash; a stored exact request returns its original status/body. Missing required keys fail, and reusing a key for a different body returns 422. Inventory adjustment, shipment, receipt receiving and PO transitions reserve the unique record before execution; a losing same-key concurrent request re-reads the committed winner instead of posting a second movement. Other idempotent endpoints can record success after execution and do not all have the same reservation behavior. Version checks still protect a client retry using a different key. Some signed-in AI operations have their own effect and replay policies (§4 and §11).
- **Replanning:** The same eligible quantities, time-zone dates and stable tie-breakers produce the same attribution and promises. Just reading the view is not moving stock. Recomputed planning rows and unresolved issues can change, while append-only ledger and shipment history remain the source for past physical movements.
- **Ledger reconciliation:** For a period with a verified opening balance, closing stock equals opening stock plus signed ledger deltas. Receipt events record the physical increments; stock adjustments record explicit reason; shipment records and ledger entries distinguish real dispatch from an allocation. Legacy reconciliation uses matching persisted evidence and does not post artificial stock.

### Concurrent mutations against the same SKU

```mermaid
sequenceDiagram
    participant A as Planner A
    participant B as Planner B
    participant API as API transactions
    participant DB as Database
    A->>API: Submit version V with command key A
    B->>API: Submit version V with command key B
    API->>DB: A locks SKU scope and reloads version V
    API->>DB: B requests same SKU scope and waits
    API->>DB: A validates, posts movement and replans
    API->>DB: A commits and releases lock, version V plus 1
    API-->>A: Success and new state
    DB-->>API: B locks and sees latest version
    API-->>B: Conflict, reload before deciding again
```

### Idempotent mutation processing

```mermaid
flowchart TD
    A["Authorize, validate payload and read idempotency key"] --> B{"Required key supplied?"}
    B -->|No| C["Reject as bad request"]
    B -->|Yes| D{"Committed key already exists for endpoint?"}
    D -->|Yes| E{"Request hash matches?"}
    E -->|Yes| F["Replay original response; no new movement"]
    E -->|No| G["Reject changed payload"]
    D -->|No| H["For protected routes, reserve key in transaction"]
    H --> I{"Won reservation?"}
    I -->|No| J["Read committed winner after waiting"]
    J --> E
    I -->|Yes| K["Lock domain rows and validate state/version"]
    K --> L{"Operation succeeds?"}
    L -->|No| M["Rollback reservation and writes"]
    L -->|Yes| N["Persist result with movement and audit; commit"]
```

## 14. Cross-Module Integration

DeepFabric does not maintain different versions of stock, promises, or shipment history for each screen. Operational writes go through shared services and validation, acquire the relevant locks, and update the underlying records. Committed records drive allocation, promise computation, analytics, and advisory context. Existing shipment and audit entries are historical facts; reallocation recomputes the current plan, not historical shipments. Rejecting a stale version or invalid action does not create a new business event.

### Inventory adjustment → allocation → ATP → exceptions → dashboards

```mermaid
flowchart TD
  Input["Planner or Supervisor enters SKU, warehouse, quantity delta and reason"] --> Gate{"Role, input, version and stock validation"}
  Gate -- "Rejected" --> Stop["Report error or version conflict; no stock change"]
  Gate -- "Accepted" --> Lock["Lock SKU / read current inventory"]
  Lock --> Inventory["Write on-hand balance, inventory transaction and audit event"]
  Inventory --> Plan["Rebuild affected SKU allocation against physical stock and eligible receipts"]
  Plan --> ATP["Update line plans and promise dates; ATP reflects remaining supply"]
  Plan --> Risk["Reconcile open exceptions and stored risk"]
  ATP --> Commit["Commit operational change"]
  Risk --> Commit
  Commit --> Views["Supply, Orders, Dashboard, Supervisor and active planning readers refresh"]
```

### Receipt receiving → inventory → procurement → allocation → order readiness

```mermaid
flowchart TD
  Input["Open inbound receipt directly or from its PO line; enter quantity"] --> Check{"Eligible receipt, current version and quantity within remainder?"}
  Check -- "No" --> Reject["Reject without adding stock"]
  Check -- "Yes" --> Stock["Post only the received quantity to physical inventory and record movement"]
  Stock --> Receipt["Advance receipt progress; keep unreceived quantity outstanding"]
  Receipt --> Linked{"Linked purchase-order line?"}
  Linked -- "Yes" --> PO["Record line progress; derive partially received or received PO status"]
  Linked -- "No" --> Plan["Recompute affected SKU allocation and exception state"]
  PO --> Plan
  Plan --> Ready["Readiness uses eligible physical allocation; expected remainder is future supply"]
  Ready --> Commit["Commit and refresh receipt, PO, inventory, readiness and audit readers"]
```

### Order confirmation → competing demand → allocation → promised dates

```mermaid
flowchart TD
  Draft["Confirm an order draft using its current version"] --> Check{"Authorized and valid demand?"}
  Check -- "No" --> Reject["Keep prior state; explain rejection"]
  Check -- "Yes" --> Add["Make outstanding active lines eligible for planning"]
  Add --> Rank["Rank competing demand by deterministic priority and tie-break rules"]
  Rank --> Plan["Allocate eligible physical stock, then eligible inbound supply"]
  Plan --> Enough{"Full outstanding quantity can be promised?"}
  Enough -- "Yes" --> Date["Calculate completion date from latest required supply"]
  Enough -- "No" --> Short["Keep shortage visible; do not invent a completion date"]
  Date --> Risk["Reconcile exceptions and publish updated plan"]
  Short --> Risk
```

### Order cancellation → released allocation → ATP → replanning

```mermaid
flowchart TD
  Cancel["Request cancellation with reason and version"] --> Check{"Cancellation allowed in current state?"}
  Check -- "No" --> Reject["Reject; neither stock nor history changes"]
  Check -- "Yes" --> Demand["Remove canceled outstanding demand from the active plan"]
  Demand --> History["Retain any prior dispatches and inventory transactions"]
  Demand --> Reallocate["Release planning reservations and reallocate to eligible competing lines"]
  Reallocate --> ATP["Recompute ATP and promises"]
  ATP --> Risk["Resolve or update applicable exceptions and append audit event"]
```

### Partial shipment → inventory deduction → remaining demand → audit

```mermaid
flowchart TD
  Action["Start partial shipment from Orders, Exceptions or Outbound"] --> Validate{"Role, version, positive dispatch and sufficient ready stock?"}
  Validate -- "No" --> Reject["Reject without changing stock or shipment history"]
  Validate -- "Yes" --> Dispatch["Record actual SKU, warehouse, quantity, timestamp and actor"]
  Dispatch --> Stock["Deduct dispatched physical stock once and record movement"]
  Stock --> Demand["Update shipped totals/status; only outstanding demand remains"]
  Demand --> Plan["Replan affected SKU demand, ATP and exceptions"]
  Plan --> Audit["Append audit record with reason and changed quantities"]
  Audit --> Show["Order detail, Shipment History and AI communication context can read factual dispatch"]
```

### Receipt delay → changed promises → risk recalculation → AI summaries

```mermaid
flowchart TD
  Input["Update or expedite an eligible receipt with reason"] --> Check{"Valid ETA, role and current version?"}
  Check -- "No" --> Reject["Reject without altering the prior ETA"]
  Check -- "Yes" --> Update["Persist ETA and record audit; keep actual received history"]
  Update --> Plan["Replan against changed availability date for outstanding receipt supply"]
  Plan --> Promise["Recompute order promises and affected receipt dependencies"]
  Promise --> Risk["Reassess delayed/shortage/late-promise exceptions and stored risk"]
  Risk --> Views["Refresh subscribed Orders, ATP, timeline, Exceptions and dashboards"]
  Risk --> Explain["On the next explicit AI request, build context from updated records"]
  Explain --> Advisory["Return validated advisory explanation / fallback, not an automatic planner action"]
```

### Role switching → authorization → navigation → cache isolation

```mermaid
flowchart TD
  Prompt["Choose another role and enter its password"] --> Exchange["Backend verifies credential and controls session cookie"]
  Exchange --> Valid{"Server verifies selected role via session read?"}
  Valid -- "No" --> Retain["Explain failure; do not activate the selected role"]
  Valid -- "Yes" --> Role["Update verified role and advance frontend session generation"]
  Role --> Reset["Reset RTK cache on role change; discard responses from old generations"]
  Reset --> Home["Navigate to selected role landing for explicit switch"]
  Home --> Requests["Request data with the verified session; backend enforces permission"]
  Role --> Signal["Signal other tabs without passing credentials"]
  Signal --> Verify["Other tabs revalidate on the server and keep their current URL"]
```

### Shared RTK Query invalidation

All feature endpoints share a single RTK Query cache. A mutation marks the affected **tags** stale; active readers refetch and unused affected entries are discarded. This is not a separate database transaction, and it does not regenerate saved AI output. Examples of the tag policy:

| Completed operation | Shared invalidation and effect |
| --- | --- |
| Order demand changes (e.g. confirm, update, cancel) | Orders, order detail, exceptions, ATP, timeline, audit. Allocation runs per SKU, so another order's plan and customer-facing promise can change; a general order tag is used rather than only the edited order ID. |
| Inventory adjustment or physical shipment | The demand-planning tags plus inventory. Order details, outbound readiness, inventory, dashboards and shipment history receive the committed state through their subscriptions. |
| Receipt create, update, cancel or linked PO confirm/cancel | Demand-planning tags plus receipts. Receipt-linked POs subscribe to receipts/inventory; Outbound and Supervisor also subscribe to receipts. Moving a receipt to In Transit uses a narrower receipt/audit invalidation. |
| Partial or complete receipt receiving; confirmation of a multi-action AI plan | Receipt-planning tags plus inventory. The same refresh reaches Procurement, Supply, Orders, Exceptions, dashboards, and Audit. |
| Dashboard analytics and catalog | Main dashboard counts subscribe to order/exception tags. Supervisor analytics subscribe to location, SKU, order, inventory, receipt, timeline, exception and audit tags. Forecast demand queries subscribe to order plus relevant catalog tags; generating a forecast is advisory and does not write operational data. |

A stale editable version can return HTTP 409; affected controls show the conflict and use refreshed server data instead of silently retrying the old write. Captured filter/page arguments determine the query key, so scoped Outbound/Supervisor reads do not present a previous filter's results as current data. Session changes isolate cached role data: direct authentication and cross-tab signals both need server verification; an endpoint 401 causes a session recheck before auth state changes. Temporary verification failure is distinguished from proven expiry. To obtain fresh advisory text after an operational change, explicitly generate or regenerate it; browsing or exporting an existing report does not contact an AI provider.

## 15. Sample Dataset and Demonstration Scenarios

Both modes are synthetic. Use the original-only fixture to see operational exceptions immediately, or a disposable expanded fixture to demonstrate statistical forecasts. **Do not reset a hosted or shared database** to run these scenarios.

| Warehouse | Code | Business timezone |
|---|---|---|
| Mumbai DC | BOM | Asia/Kolkata |
| Delhi DC | DEL | Asia/Kolkata |
| Bengaluru DC | BLR | Asia/Kolkata |

The catalog seed defines the starting on-hand balances below **before** the fixture ships or cancels example orders. A zero may not need its own inventory balance row.

| SKU | Product | Unit | Catalog lead time | BOM | DEL | BLR |
|---|---|---|---:|---:|---:|---:|
| SKU-1001 | Wireless Mouse | each | 7 days | 50 | 30 | 0 |
| SKU-1002 | Mechanical Keyboard | each | 10 days | 20 | 0 | 15 |
| SKU-1003 | USB-C Hub | each | 7 days | 100 | 40 | 60 |
| SKU-1004 | 27in Monitor | each | 14 days | 10 | 0 | 0 |
| SKU-1005 | Laptop Stand | each | 5 days | 0 | 80 | 25 |
| SKU-1006 | Webcam HD | each | 7 days | 15 | 15 | 0 |
| SKU-1007 | Noise-Cancel Headset | each | 10 days | 5 | 0 | 0 |
| SKU-1008 | Docking Station | each | 14 days | 0 | 0 | 12 |
| SKU-1009 | Ethernet Cable 5m | box | 3 days | 200 | 150 | 100 |
| SKU-1010 | Power Strip | each | 5 days | 60 | 0 | 40 |
| SKU-1011 | Label Printer | each | 21 days | 4 | 0 | 0 |
| SKU-1012 | Thermal Labels | roll | 3 days | 300 | 120 | 0 |
| SKU-1013 | Barcode Scanner | each | 14 days | 0 | 8 | 0 |
| SKU-1014 | Shipping Carton | case | 3 days | 500 | 300 | 200 |
| SKU-1015 | Pallet Wrap | roll | 3 days | 80 | 0 | 20 |

The 12 fictional suppliers cover all 15 catalog SKUs through 32 supplier/SKU relationships. Supplier/SKU-specific procurement lead time can differ from the catalog lead time. Supplier regional code prefixes make the fixture easy to browse; they are not a supplier-to-warehouse database relationship. Contacts use fictitious details and reserved domains.

| Supplier prefix | Four fictional suppliers |
|---|---|
| `DEMO-BOM-` | Harborvia Display Distribution, Konkan Crest Power Components, Dockmere Peripherals, WestQuay Protective Packaging |
| `DEMO-DEL-` | Aravex Input Devices, Yamuna Crest Auto-ID Supply, Northline Signal & Power Supply, Kesargate Carton & Wrap |
| `DEMO-BLR-` | NandiArc Workspace Electronics, Deccan Veil Audio & Imaging, Cubbon Rise Workspace Hardware, Kaveri Grid Label & Scan |

### Reproducible business walkthroughs

Use fresh original-only data in a disposable environment. Check dates in your own seed run, because its base date moves. Review the records before each mutating scenario; scenarios can change one another's allocations if run on the same fixture.

| Scenario | Walkthrough and expected evidence |
|---|---|
| Competing demand and deterministic tie-break | Sign in as Planner. Compare `O-2002`, `O-2001`, `O-2003` and `O-2004` for SKU-1004. The higher-priority six-unit request takes stock before lower-priority demand. In the original scenario `O-2001` gets four on hand and two from `R-101`. Compare the SKU timeline to both order details. For a same-priority example inspect `O-3001` and `O-3002` sharing four SKU-1011 units. |
| Delayed, canceled, and overdue inbound | Open Supply Management → Inbound Receipts. Find `R-102` (supplier delay), `R-103` (canceled), and `R-104` (past ETA and in transit on the sample). Follow the affected orders in Exceptions and compare current promises. `O-4003` is the shortage case tied to canceled `R-103`; another order has first claim on part of SKU-1007 stock. Verify the actual status before moving or receiving any receipt. |
| Partial shipment and eventual completion | Open Outbound for `O-2001`. Release if needed, preview and confirm only four physically ready units, then inspect Shipment History. In this disposable walkthrough, receive `R-101`, refresh the remaining order readiness, and ship the remaining two if eligible. The shipment history now shows two actual movements rather than an invented six-unit dispatch before receiving. Compare Audit and the customer draft. |
| Supplier and Procurement | Select the demo supplier that supplies SKU-1004 (for example `DEMO-BOM-01`). Create a PO line for five units, approve and confirm it, then follow its generated receipt. Receive two; Procurement should show `PARTIALLY_RECEIVED` with three outstanding. Receive three and verify `RECEIVED` without Cancel. In a separate PO, cancel only the unreceived portion with a reason and verify already credited stock is unchanged. |
| AI-POWERED exception and customer explanation | Before or after the approved sample shipment, open an order's exception summary or generate its customer draft. Compare which units are already shipped, allocated, outstanding, or backordered against recorded data. Keep the draft advisory until edited and saved. In mock mode the example works without external credentials. |
| AI-POWERED Planner Note | In the AI workspace describe an intended existing action, e.g. moving an affected SKU line to a named eligible warehouse or expediting a known receipt. Review the resolved IDs and preview, verify that nothing lasting changes before confirmation, and cancel if the proposed operational result is not appropriate. |
| AI-POWERED Supervisor report | Sign in as Supervisor, pick a warehouse/report period and generate a report. Inspect the compact summary, View Full Report, Copy and Print/Save as PDF flow. Check that opening the existing result does not regenerate it. |
| Forecast and sparse-history handling | On the expanded fixture, choose SKU-1001/BOM for an increasing series or SKU-1008/DEL for intermittent demand. Change 7 to 90 days. Compare the historical and projected points and the synthetic-data notice. Switch to SKU-1015/BLR for empty/insufficient history. One sparse comparison is SKU-1015/BOM. Do not mistake a displayed historical error score for operational accuracy. |

### Expanded history provenance

The 360-day fixture uses a fixed random seed, an anchor date, SKU/site profiles, and completed business dates. It includes stable, increasing, decreasing, intermittent and seasonal **input** patterns; seasonal inputs do not imply that the forecast engine has a dedicated seasonal model. Sparse and empty combinations are intentional. The exact verified snapshot used 360 completed IST days ending December 12, 2026, with seed 2045.

| Item | Exact archived count |
|---|---:|
| Additional orders beyond the 28 originals | 4,159 |
| Additional order lines | 5,801 |
| Historical receipt rows | 5,650 |
| Historical receipt events | 5,650 |
| Historical shipments | 5,650 |
| Historical inventory ledger rows | 11,300 |
| Historical audit rows | 27,807 |

Historical receipts funded their corresponding historical shipments in the archive. The synthetic ledger independently closes to zero by SKU, warehouse and day, leaving original current stock and active allocations intact. Existing business identifiers and history are kept separate with reserved synthetic identifiers. The same anchor and seed reproduce the same fixture; another day's local run changes the date range. The seeded original order timestamps, actual today-relative dates and archive parameters should not be confused with the reviewed immutable snapshot. Results on synthetic records do not establish real-world forecast accuracy. The exact archive append was rehearsed offline with zero-write replay; it was **not** imported into hosted Supabase.

## 16. Security and AI Safety

| Boundary | Implemented behavior and limitations |
|---|---|
| Role and authorization | The backend determines role and checks capability for protected reads and writes. The UI hides unavailable actions as a convenience, not a security control. Optional guest reads are restricted to designated synthetic-demo routes. Supervisor can perform Planner work, but Supervisor identity remains in audit. |
| Session | An opaque HttpOnly cookie is checked against hashed server-side session state on the reviewed integrated build. Hosted cookies are Secure, SameSite=None and partitioned. Role changes rotate a session; sign-out revokes it. An unexpired, permitted route survives refresh; temporary DB verification failure is not authoritative logout. No new password storage in the browser. |
| Credentials and origins | Keep role tokens, database URLs and provider keys in backend environment secrets. CORS uses only configured exact origins, and cookie-based writes and exchanges check the origin. A role selected on the client cannot itself grant access. Hosted settings require appropriate distinct credentials. |
| Request controls | Typed schemas validate quantities, dates, identifiers, ranges and inputs. Authentication exchanges are attempt-limited; AI requests have their own rate/deadline controls. Locks, version checks, transaction guards and idempotency limit inconsistent writes; see [Concurrency](#13-concurrency-determinism-and-data-integrity). |
| Hosted database | Restricted runtime grants, a distinct migration role where configured, TLS, and private objects reduce access. Server-owned sessions and private report audit must not be exposed to browser roles. Review database project, privileges, backup, and migration before any write. |
| AI-POWERED advice and actions | Only scoped factual context is sent, with bounded prompts and structured validation. Unknown or ambiguous operational references require clarification. Prompt contents and provider responses do not grant authorization. Review proposed changes; only a supported confirmed action can reach the regular operational service. Generated wording should be checked before sending externally. |

This is demonstration authentication, not enterprise identity management. Role passwords can be shared by reviewers; they do not establish the identity of an individual employee. No organization SSO, per-user accounts, multifactor authentication or production security certification is claimed. Do not enable demo credential relaxations for operational data. A production deployment would require individual identity, rotation and monitoring appropriate to its environment, private data handling, and a recovery and incident-response procedure. AI fallbacks are not a substitute for factual review, and secrets must not be put in notes or descriptions.

```mermaid
flowchart TD
  A["Reviewer opens app or submits AI-POWERED input"] --> B{"Backend session, role and origin valid?"}
  B -- "No" --> C["Reject protected access"]
  B -- "Yes" --> D["Validate scope, rate and input"]
  D --> E{"Advisory or operational proposal?"}
  E -- "Advisory" --> F["Show or save only with permitted advisory controls"]
  E -- "Proposal" --> G["Resolve exact entities and preview with no lasting writes"]
  G --> H{"Reviewer confirms valid, unchanged plan?"}
  H -- "No" --> I["No operational change"]
  H -- "Yes" --> J["Run the same authorized transactional domain action"]
  J --> K["Record audit and refresh affected readers"]
```

## 17. Testing and Quality Assurance

The checks below distinguish **the documented integrated checkpoint** (`679985912d95367fc5587fe420bf1060aa6712df`) from earlier regression runs and the hosted build. Counts are not cumulative and are not claims that every outcome was re-run at every commit.

| Scope | Revision and verified result |
| --- | --- |
| Fresh-clone local startup | `6799859`, Python 3.12.16 and Node.js 24.24.0: virtual environment and dependency installation, MySQL schema/user creation, Alembic upgrade, original-only seed (28 orders), API documentation and health, and Vite proxy all verified on a disposable instance. Focused run: eight backend integration tests and seven frontend auth tests passed. |
| Fresh-clone backend unit tests | `6799859`: **77 passed** without a database. Fresh virtual environment install, Alembic single-head inspection (`75b1f0e419c2`), Ruff lint/format and mypy also passed. Inspecting the head does not itself apply migrations. |
| Targeted reviewer-session backend regression | `6799859`: **39 passed** on isolated MySQL. |
| Full backend regression | `2f724bc`: **279 passed on MySQL** and **279 passed on PostgreSQL**. These are separate runs of the same suite, not 558 distinct tests. The final checkpoint changes a backend cache-policy extraction, import ordering and test typing; these full runs are recorded against `2f724bc`, not attributed to `6799859`. |
| Full frontend regression | `6799859`: **92 passed across 21 files** in a fresh clone. The lockfile install, ESLint, Prettier, and TypeScript/Vite production build passed. |
| Actual Chromium reviewer-session verification | `2f724bc`: headed Chrome on isolated MySQL checked Planner, Support and Supervisor sign-in and deep-link persistence across normal refresh, hard refresh and a new tab, both over local HTTP and simulated distinct-site HTTPS with third-party cookie blocking. Open tabs synchronized role changes and sign-out, startup waited for server verification, a simulated session-check 503 showed an explicit Retry, and retry restored the same role/URL from the real API. A Support session also survived replacement of the API process. This is not an authenticated Render run. |
| Actual Chromium Procurement verification | `91f0476`: eight rendered UI case groups plus a separately tested API replay/rejection group. Single- and multi-line receipt, partial and complete progress, stale/over-quantity handling, refresh, cancellation of unreceived remainder, and protected controls were exercised on disposable MySQL. Four exact physical credits were reconciled in SQL; no duplicate credit or stock reversal. **11 additional routes** passed read-only navigation and refresh; these were not complete workflows. Standalone cancellation of a wholly unreceived PO was not browser-tested in that run. |

**What the tests cover.** Backend unit tests protect deterministic allocation, Available-to-Promise (ATP), order tie-breakers and forecast behavior without calling an AI provider. API integration tests exercise real schema migrations and transactional workflows: stock/receipt/shipment ledgers, purchase order-to-receipt progress, version conflicts, idempotent replay, audit and role boundaries. Concurrency cases use independent transactions to check locking, stale writes and no double credit. Compare before/after counts and business quantities, not simply HTTP status. Frontend Vitest covers route guards, input validation, queries/caching, failure feedback and accessible controls; the production build runs TypeScript and bundles the app. Actual Chrome supplements component tests by using browser controls, deep links, cookie behavior and responsive views. Responsive evidence is case- and viewport-specific, not comprehensive screen or Firefox/Safari parity. AI provider behavior is exercised with controlled mocks or simulated responses (including quota/error handling) separately from live credentials. Forecast validation uses deterministic synthetic series and checks eligibility, insufficient-data behavior and provenance; it is not evidence of accuracy on genuine customer demand.

**Reproduce locally.** Use a disposable database specifically created for testing; the test fixtures reset application tables. Do not use an existing local operational database or any hosted production database. Full backend tests read `TEST_DATABASE_URL`; use a dedicated MySQL database for the required reviewer path and a separate PostgreSQL database for optional hosting-parity coverage.

```sh
# backend/ (activated virtual environment)
python -m pip install -e ".[dev]"
python -m pytest
ruff check app scripts tests
ruff format --check app scripts tests
mypy app
```

```sh
# frontend/
npm ci
npm test -- --maxWorkers=1 --minWorkers=1
npm run lint
npm run format:check
npm run build
```

Use the project engineering guidelines for engineering gates: keep database queries in repositories, transaction and use-case rules in services, and deterministic calculations in engines; share app-wide logic, keep types explicit and audit all state changes. Follow the size targets and record exceptions rather than presenting a passing test suite as proof that all structural rules are met. The matrix does not establish live auth, live provider quotas or hosted migration health for this unpublished checkpoint. See [Procurement and Purchase Orders](#316-procurement-and-purchase-orders) for its specific operational checks.

## 18. Deployment

**[Open the live synthetic demo](https://deepfabric-control-tower.onrender.com)** · **[API health](https://deepfabric-control-tower-api.onrender.com/api/v1/health)**. Public access is read-only for approved synthetic demo routes. A health response proves connectivity at that moment; it does not prove that a specific commit, migration, role workflow or provider was tested.

```mermaid
flowchart LR
    G["GitHub: reviewed main and deployment/supabase"] -->|"Approved, pinned build"| R1["Render Static Site: React bundle, dist"]
    G -->|"Approved, pinned build"| R2["Render Web Service: FastAPI, one worker"]
    G -->|"Rehearsed and separately approved"| M["Schema-owner migration job: Alembic plus runtime grants"]
    U["Browser"] -->|"HTTPS; SPA routes rewrite to index.html"| R1
    U -->|"HTTPS API; exact CORS origin and HttpOnly cookie"| R2
    R2 -->|"SQLAlchemy + Psycopg via TLS Session Pooler"| D["Supabase PostgreSQL: private deepfabric schema"]
    M -->|"Verified backup before additive DDL"| D
    R2 -->|"Optional server-side mock or configured AI provider"| AI["AI provider"]
```

**Environment configuration.** Local development and the take-home use MySQL, usually with the Vite dev proxy and relative `/api/v1`. Hosted PostgreSQL is an optional runtime, not a replacement for MySQL instructions. Render builds the static site from `frontend/` using `npm ci && npm run build`, publishes `dist`, and rewrites SPA paths to `/index.html`. Render builds the API from `backend/` with `python -m pip install .`, starts Uvicorn on `$PORT` with one worker, and checks `/api/v1/health`. The frontend gets only the public `VITE_API_BASE_URL`, including `/api/v1` once. Keep reviewer credentials, optional provider keys, database URL and the Supabase CA in backend secrets; exact frontend origins go in `CORS_ORIGINS`. Use the verified Supabase Session Pooler and `sslmode=verify-full` with the project CA. Keep the schema out of the browser-facing Data API and use separate restricted runtime and schema-owner roles.

**Version snapshot (13 December 2026, read-only verification).** The following are distinct checkpoints, not a declaration that the integrated code is currently hosted:

| Surface | Observed source revision |
| --- | --- |
| Application source on GitHub `main` and `deployment/supabase` (excluding README-only commits) | `0c9b07e123e5c1d335836d6dfab697d491c96750` |
| Render live static frontend | `c2b98e99bb2218e17a0225a93acd2bc350cf2a24` |
| Render live backend API | `e9a934d1a36a29e0ffc191c2cc6128e25080a03b` |
| Documented integrated source, not hosted in this snapshot | `679985912d95367fc5587fe420bf1060aa6712df` |

Both Render services track `deployment/supabase`; Auto-Deploy was disabled. A branch update is not a deploy. Re-check release SHAs and Render deployment state rather than treating this snapshot as current indefinitely.

**Gated release and recovery.**

1. Pin the reviewed release and last compatible frontend/API deploy IDs and schema revision. Confirm the Supabase project, role and schema. Take a native backup or verified recovery point and rehearse restoration on a disposable target. Do not reset production or run a development seeder there.
2. Rehearse the exact additive migrations and grants on a disposable PostgreSQL target seeded with representative pre-upgrade data. Before moving the hosted API, apply only independently approved migrations with the schema-owner connection, outside the Render runtime/start command. For this checkpoint, `b64d9c201f8e` adds receipt/PO progress fields and backfills from linked records without replaying stock movements; `75b1f0e419c2` adds private hashed reviewer-session storage. Apply and verify the scoped runtime grants and row-security policy after Alembic. Do not put owner credentials into the API service. Existing in-memory logins require one sign-in when moving to durable sessions.
3. Synchronize `main` and `deployment/supabase` only after source/security/data checks pass and publication is authorized. Trigger both Render builds with separately approved deployment scope, pinning verified SHAs. Verify schema head and runtime access, the API health and both live build hashes; then use a browser to check login, deep links and role boundaries. Keep production verification read-only unless a particular mutation was explicitly approved.
4. For a critical regression, consider code rollback only when the old build understands all newly written states. In particular, **do not blindly redeploy pre-Procurement code after partial receipts have been recorded**; the migration deliberately refuses destructive downgrade. Prefer a compatible roll-forward or an independently approved, rehearsed data recovery plan. A compatible auth code rollback can leave the auth-only table in place but will not reuse its durable sessions. Do not restore over newer records or downgrade production as part of routine application rollback.

## 19. Engineering Decisions and Tradeoffs

| Decision | Benefit | Tradeoff or boundary |
|---|---|---|
| Deterministic allocation with explicit tie-breaks | The same supply, order data and business date produce a reproducible and explainable plan. Planners can trace a decision to stock, a receipt, a priority or a stable tie-breaker. | This is a defined allocation policy, not a global optimizer for transfer cost, carbon, or minimum touches. |
| Authoritative backend and relational database | Concurrent users read and change the same plan. Client-side state cannot override stock, role or lifecycle rules. | Service and database availability matter; a read-only cache cannot safely accept offline writes. |
| RTK Query for server state | A receipt, shipment or cancellation can refresh affected screens through shared tags, while role changes clear old protected results. | Very broad changes refetch several active views. Fine-grained server events, partitions, or selective refresh may be useful at higher volumes. |
| Per-SKU sorted locks, versions, and idempotency | Keeps competing writes deterministic, blocks stale edits, and avoids crediting the same physical movement twice on a replay. | Hot SKUs serialize writers. Clients must keep the original key for a network retry and get a current version for a genuinely new change. |
| Separate stock, allocations, promises and dispatch | An inbound commitment does not become stock until it arrives. Replanning cannot erase an actual shipment or stock movement. | A fully allocated order may still be non-dispatchable. Metrics must label their time and supply scope. |
| Preview and confirm AI-POWERED operations | A model can propose useful work without weakening domain controls; the planner can inspect the impact and decline. | More review steps than automatic execution. Some ambiguous or stale inputs must be clarified or regenerated. |
| Constrained AI + deterministic fallback | A demo or throttled provider can still explain grounded facts in supported workflows; quota is respected and writes remain deterministic. | Model output and fallbacks are not interchangeable in tone or depth; their provenance and limits should remain visible. |
| Statistical forecasting separate from AI-POWERED language | Forecast numerical decisions have a documented signal, chronology, error calculation and limitations. The LLM does not invent forecast numbers. | The implemented SKU-and-warehouse demand models do not solve inventory planning, seasonal fitting, stockout dates, or supplier replenishment optimization. |
| Reproducible synthetic history | Enables repeatable engineering and demonstration without exposing private business records. It includes sparse and atypical cases. | Its distribution differs from production. Synthetic MAE and performance do not establish operational accuracy or production scale. |
| Shared database-backed reviewer sessions | A restored app worker can validate an existing opaque cookie without storing raw cookie values or passwords. | Adds a small authenticated lookup and an auth migration. Database availability affects validation; role passwords still do not identify users individually. |
| MySQL primary with tested PostgreSQL compatibility | Local development matches the assignment setup while hosted deployments have a PostgreSQL option. | SQL dialect, locking, identifier comparison, role grants and migrations must be checked on both engines. |

## 20. Future Scope and Known Limitations

| Status | Scope |
|---|---|
| Implemented in the reviewed integrated build | Operational catalog and supply, orders, allocation/ATP/promising, outbound, audit, exceptions and Planner actions; suppliers and partial/per-line Procurement receiving; Supervisor dashboard; five AI-POWERED workflows; statistical demand forecasting; durable reviewer sessions. |
| Implemented but not yet promoted to the live demo | The reviewed Procurement reconciliation and durable-session fixes, and the synthetic-history provenance and archive support described in this guide. In particular, the hosted demo should not be described as containing the expanded history. Verify the actual deployed API and frontend commits before any rollout claim. |
| Limited or only partially verified | Reviewer auth is shared by role, not individual identity. Some legacy canceled POs with contradictory receipt evidence require manual review. Browser/report coverage is scoped rather than exhaustive; OS-native print dialog behavior and real secondary provider failure modes are not inferred from controlled simulations. Existing oversized source areas and an exhaustive per-role/viewport UI matrix remain follow-up work. |
| Not implemented | Inventory forecasting, projected stockout dates, intelligent replenishment quantities or order dates, AI Forecasting Insights, and automatic forecast-based purchase orders. The application’s present-day shortage and risk indicators are not predictive stockout forecasts. |
| Further testing and scaling | Profile large active queues, aggregate/read queries, index behavior, provider and DB outage scenarios, multi-instance concurrency, workload and cold-start behavior in a representative hosted environment. Free-host latency and synthetic dataset measurements are not production capacity claims. |
| Hosted historical data | A verified compatible deployed experience and a restore-tested current hosted database backup are prerequisites before appending the exact archive or claiming hosted forecast verification. No reset or live import is part of this documentation update. |
