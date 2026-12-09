# Architecture

## Layers
- **Frontend (`frontend/src/`)**: React + TypeScript + Redux Toolkit (RTK Query) + CSS Modules.
- **Routers (`backend/app/routers/`)**: HTTP parsing, auth/RBAC dependencies, `Idempotency-Key` boundary.
- **Services (`backend/app/services/`)**: Business rules, `sku_locks` acquisition, `recompute_skus`, `audit_log`.
- **Repositories (`backend/app/repositories/`)**: SQLAlchemy queries (`order_search.py`, `orders.py`, `supply.py`, `catalog.py`).
- **Engine (`backend/app/engine/`)**: Pure deterministic allocation & ATP functions with zero I/O.

```mermaid
flowchart LR
  UI[React + RTK Query] -->|Bearer + Idempotency-Key| API[FastAPI Routers]
  API --> SVC[Services + sku_locks]
  SVC --> ENG[Pure Engine]
  SVC --> DB[(MySQL 8 READ COMMITTED)]
  SVC --> AI[AI Provider + Breaker]
```
