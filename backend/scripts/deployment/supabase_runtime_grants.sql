-- Run as the schema-owner migration role after Alembic upgrade; not as the runtime.
-- Explicitly scoped table and sequence grants. No CREATE, TRUNCATE or migrations access.
GRANT SELECT ON deepfabric.skus, deepfabric.sku_locks, deepfabric.locations,
  deepfabric.inventory_balances, deepfabric.inventory_transactions, deepfabric.receipts,
  deepfabric.receipt_events, deepfabric.orders, deepfabric.order_lines, deepfabric.allocations,
  deepfabric.line_plans, deepfabric.shipments, deepfabric.order_exceptions, deepfabric.audit_log,
  deepfabric.idempotency_keys, deepfabric.ai_interactions, deepfabric.ai_proposals,
  deepfabric.suppliers, deepfabric.supplier_skus, deepfabric.purchase_orders,
  deepfabric.purchase_order_lines, deepfabric.order_communications
TO deepfabric_runtime;
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA deepfabric TO deepfabric_runtime;
GRANT INSERT, UPDATE ON deepfabric.skus, deepfabric.locations, deepfabric.inventory_balances,
  deepfabric.receipts, deepfabric.orders, deepfabric.order_lines, deepfabric.order_exceptions,
  deepfabric.ai_interactions, deepfabric.ai_proposals, deepfabric.suppliers,
  deepfabric.supplier_skus, deepfabric.purchase_orders, deepfabric.purchase_order_lines TO deepfabric_runtime;
GRANT INSERT ON deepfabric.sku_locks, deepfabric.inventory_transactions, deepfabric.receipt_events,
  deepfabric.shipments, deepfabric.audit_log, deepfabric.idempotency_keys,
  deepfabric.order_communications TO deepfabric_runtime;
-- SELECT FOR UPDATE requires UPDATE privilege on at least one column.
GRANT UPDATE (sku_id) ON deepfabric.sku_locks TO deepfabric_runtime;
GRANT INSERT, DELETE ON deepfabric.allocations, deepfabric.line_plans TO deepfabric_runtime;
GRANT DELETE ON deepfabric.supplier_skus TO deepfabric_runtime;
