# API Reference (`/api/v1`)

## `GET /api/v1/orders`
Search, filter, sort, and paginate orders. Accessible to Planner, Supervisor, Support, and anonymous users only when public-demo reads are enabled.

### Query Parameters (all optional, combined with AND)
- `q`: Case-insensitive partial match on `order_number` or `customer_name` (`%` and `_` treated as literal text).
- `status`: `DRAFT` | `CONFIRMED` | `FULFILLING` | `PARTIALLY_SHIPPED` | `SHIPPED` | `CANCELED`
- `priority`: `HIGH` | `MED` | `LOW`
- `exception_type`: `LATE_PROMISE` | `BACKORDER` | `DELAYED_RECEIPT` | `CANCELED_RECEIPT` | `HIGH_PRIORITY_SHORTAGE` (orders with at least one open exception of this type)
- `date_field`: `created` (default) | `requested` | `promised`
- `date_from`, `date_to`: `YYYY-MM-DD`, inclusive (`date_from > date_to` returns `422`).
- `sort`: `oldest` | `newest` (default) | `promised_date` (nulls last) | `risk`
- `page`: integer >= 1 (default `1`)
- `page_size`: integer `1..100` (default `20`)

### Response (`200 OK`)
```json
{
  "items": [
    {
      "id": 1,
      "order_number": "ORD-100",
      "customer_name": "Alpha Corp",
      "priority": "HIGH",
      "status": "CONFIRMED",
      "requested_ship_date": "2026-12-10",
      "promised_date": "2026-12-09",
      "risk_score": 45,
      "open_exception_types": ["HIGH_PRIORITY_SHORTAGE"],
      "version": 2,
      "created_at": "2026-12-09T02:00:00"
    }
  ],
  "total": 1,
  "page": 1,
  "page_size": 20
}
```

---

## AI Endpoints (`/api/v1/ai`)

Proposal mutations and exception-summary requests require `Idempotency-Key`. In this section, ‘Planner’ access includes Supervisor.

- **`POST /api/v1/ai/proposals`** (`planner` only) — Body: `{"note": "1-2000 chars"}`. Returns `201` with `AiProposalResponse` (parsed actions + dry-run `preview` + `entity_versions`). Rate-limited (`429` + `Retry-After`); `502` on invalid JSON; `503` on provider/breaker failure.
- **`GET /api/v1/ai/proposals`** (`planner` only) — Paginated list (`page`, `page_size`).
- **`GET /api/v1/ai/proposals/{id}`** (`planner` only) — Single proposal detail.
- **`POST /api/v1/ai/proposals/{id}/preview`** (`planner` only) — Body: `{"action_indices": [int]}`. Re-runs savepoint dry-run for the selected subset.
- **`POST /api/v1/ai/proposals/{id}/confirm`** (`planner` only) — Applies selected actions atomically (`200`). Returns `409` if already decided, entity versions changed, or resulting plans differ from preview.
- **`POST /api/v1/ai/proposals/{id}/reject`** (`planner` only) — Marks proposal `REJECTED` (`200`).
- **`POST /api/v1/ai/orders/{order_id}/exception-summary`** (authenticated reviewers) — Advisory `{what_happened, current_plan, next_best_actions}` (`200`), or `422` if order has no open exceptions.
- **`POST /api/v1/ai/orders/{order_id}/customer-message`**, **`POST /api/v1/ai/shortage-insights?sku_id={id}`** (authenticated reviewers) — Generate advisory drafts or shortage insights; neither alters orders or stock.
- **`GET /api/v1/ai/interactions`** (`planner` only) — Paginated `ai_interactions` audit log.


## Additional Endpoints (Phase 9A / Phase 11)
- `GET /api/v1/skus/{id}/timeline?location_ids=1,2` (planner/support, read-only): returns time-phased supply/demand events with running balance per location.
- `POST /api/v1/receipts/bulk` (planner, `Idempotency-Key` required): all-or-nothing bulk receipt creation (max 100) with single SKU recompute.

## Reviewer sessions
- **`POST /api/v1/reviewer-session?role={role}`** exchanges the configured credential in the Bearer header for an HttpOnly cookie. A successful switch revokes the old cookie session. Failure does not revoke it.
- **`GET /api/v1/me`** resolves the cookie session. Opted-in public demo visitors are identified as `guest` only on designated reads.
- **`DELETE /api/v1/reviewer-session`** revokes the current cookie session. Session exchange and cookie-authenticated writes require an allowed origin.

## Supervisor and forecasting
- **`GET /api/v1/supervisor/dashboard`** accepts warehouse, SKU, severity, risk, priority, and date filters plus issue pagination. **`POST /api/v1/supervisor/reports`** generates an advisory report for the selected scope and requires an idempotency key. Both are Supervisor-only.
- **`GET /api/v1/forecasting/demand`** takes `sku_id`, `location_id`, and `horizon_days` (7, 14, 30, 60, or 90). Planner and Supervisor receive an advisory projection or insufficient-data result. Synthetic and mixed demand provenance is returned explicitly; this endpoint does not change operational records.
