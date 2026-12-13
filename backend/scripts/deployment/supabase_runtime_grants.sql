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

-- Supervisor reports are append-only and not part of the general AI history.
-- PostgreSQL INSERT ... RETURNING requires SELECT on the returned columns.
GRANT INSERT ON deepfabric.supervisor_report_audit TO deepfabric_runtime;
GRANT SELECT (id, created_at) ON deepfabric.supervisor_report_audit TO deepfabric_runtime;
-- Reserving an idempotency key before calling the provider finalizes only its response.
GRANT UPDATE (response_body) ON deepfabric.idempotency_keys TO deepfabric_runtime;

-- Browser-facing roles have no policy for this table; only the API runtime
-- can read, issue and revoke hashed reviewer sessions.
GRANT SELECT, INSERT, DELETE ON deepfabric.reviewer_sessions TO deepfabric_runtime;
DROP POLICY IF EXISTS reviewer_sessions_runtime ON deepfabric.reviewer_sessions;
CREATE POLICY reviewer_sessions_runtime ON deepfabric.reviewer_sessions
  FOR ALL TO deepfabric_runtime USING (true) WITH CHECK (true);
