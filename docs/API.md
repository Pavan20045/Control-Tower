# API Reference (`/api/v1`)

## `GET /api/v1/orders`
Search, filter, sort, and paginate orders in MySQL. Accessible to `planner` and `support`.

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
