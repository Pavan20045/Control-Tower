# State Machines

## Order State Machine
```mermaid
stateDiagram-v2
  [*] --> DRAFT
  DRAFT --> CONFIRMED: confirm
  DRAFT --> CANCELED: cancel
  CONFIRMED --> FULFILLING: release
  CONFIRMED --> CANCELED: cancel
  FULFILLING --> PARTIALLY_SHIPPED: ship (partial)
  FULFILLING --> SHIPPED: ship (full)
  FULFILLING --> CANCELED: cancel
  PARTIALLY_SHIPPED --> SHIPPED: ship / line complete
  PARTIALLY_SHIPPED --> CANCELED: cancel remainder
```

## Receipt State Machine
```mermaid
stateDiagram-v2
  [*] --> PLANNED
  PLANNED --> IN_TRANSIT: ship-in-transit
  PLANNED --> RECEIVED: receive
  PLANNED --> CANCELED: cancel
  IN_TRANSIT --> RECEIVED: receive
  IN_TRANSIT --> CANCELED: cancel
```

## Exception Lifecycle
Upserted by `(order_line_id, exception_type)`:
- Condition true & none exists -> insert with `first_detected_at = now`, `resolved_at = NULL`.
- Condition true & resolved -> reopen (`resolved_at = NULL`, `first_detected_at = now`).
- Condition false & open -> set `resolved_at = now`.
