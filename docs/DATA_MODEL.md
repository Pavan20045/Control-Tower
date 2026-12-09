# Data Model (MySQL 8.x)

All event timestamps are `DATETIME` UTC; business dates (`requested_ship_date`, `promised_ship_date`, `manual_promised_date`) are `DATE`.

1. **`skus`**: `id`, `sku_code` (UNIQUE), `name`, `unit_of_measure`, `lead_time_days`, `version`, `created_at`, `updated_at`.
2. **`sku_locks`**: `sku_id` (PK, FK -> `skus.id`). Row-lock target (`SELECT ... FOR UPDATE`) to serialize per-SKU recomputation.
3. **`locations`**: `id`, `code` (UNIQUE), `name`, `timezone`, `version`, `created_at`, `updated_at`.
4. **`inventory_balances`**: `id`, `sku_id`, `location_id`, `on_hand_qty`, `version`, `updated_at`. `UNIQUE(sku_id, location_id)`, `idx_balance_sku`, `idx_balance_loc`.
5. **`inventory_transactions`**: Append-only ledger (`id`, `sku_id`, `location_id`, `delta_qty`, `balance_after`, `tx_type` `ADJUSTMENT|RECEIPT|SHIPMENT`, `reference_type`, `reference_id`, `reason`, `actor`, `created_at`). `idx_inv_tx_sku_loc_time`.
6. **`receipts`**: `id`, `receipt_code` (UNIQUE), `sku_id`, `location_id`, `quantity`, `expected_arrival_time`, `original_expected_arrival_time`, `status` (`PLANNED|IN_TRANSIT|RECEIVED|CANCELED`), `received_at`, `canceled_at`, `version`, `created_at`, `updated_at`. `idx_receipts_sku_status_eta`, `idx_receipts_eta`.
7. **`receipt_events`**: `id`, `receipt_id`, `event_type`, `quantity_received`, `actor`, `created_at`. `UNIQUE(receipt_id, event_type)`.
8. **`orders`**: `id`, `order_number` (UNIQUE), `customer_name`, `priority`, `status`, `requested_ship_date`, `preferred_location_id`, `confirmed_at`, `canceled_at`, `cancel_reason`, `version`, `created_at`, `updated_at`. `idx_orders_status_priority`, `idx_orders_created`, `idx_orders_customer`.
9. **`order_lines`**: `id`, `order_id`, `sku_id`, `requested_qty`, `shipped_qty`, `preferred_location_id`, `manual_promised_date`, `manual_override_reason`, `canceled_at`, `created_at`, `updated_at`. `idx_order_lines_order`, `idx_order_lines_sku`.
10. **`line_plans`**: `id`, `order_id`, `order_line_id` (UNIQUE), `sku_id`, `planned_location_id`, `allocated_qty`, `backordered_qty`, `promised_ship_date`, `promise_reason`, `computed_at`. `idx_line_plans_sku`, `idx_line_plans_promised`.
11. **`allocations`**: `id`, `order_id`, `order_line_id`, `sku_id`, `location_id`, `source_type` (`ON_HAND|RECEIPT`), `receipt_id`, `qty`, `available_date`. `idx_alloc_sku`, `idx_alloc_line`, `idx_alloc_receipt`.
12. **`shipments`**: `id`, `order_id`, `order_line_id`, `location_id`, `qty`, `shipped_at`, `actor`. `idx_shipments_order`.
13. **`order_exceptions`**: `id`, `order_id`, `order_line_id`, `sku_id`, `exception_type`, `severity`, `risk_score`, `message`, `first_detected_at`, `resolved_at`. `UNIQUE(order_line_id, exception_type)`, `idx_exc_order`, `idx_exc_sku`, `idx_exc_type_risk`.
14. **`idempotency_keys`**: `id`, `idempotency_key`, `endpoint`, `request_hash`, `status_code`, `response_body`, `created_at`. `UNIQUE(idempotency_key, endpoint)`.
15. **`audit_log`**: `id`, `request_id`, `actor`, `role`, `action`, `entity_type`, `entity_id`, `before_json`, `after_json`, `reason`, `created_at`. `idx_audit_entity`, `idx_audit_created`.
16. **`ai_interactions`**: `id`, `feature`, `provider`, `model`, `prompt_version`, `input_text`, `raw_output`, `parsed_output`, `decision`, `latency_ms`, `error`, `actor`, `created_at`.
17. **`ai_proposals`**: `id`, `interaction_id`, `status`, `actions`, `selected_indices`, `entity_versions`, `preview`, `created_by`, `created_at`, `decided_by`, `decided_at`.
