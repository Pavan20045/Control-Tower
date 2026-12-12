-- Run with the data-only dump in the same psql -1 transaction, ON_ERROR_STOP=1.
-- The operator must verify the project/host independently; database name alone is not a project ID.
SELECT pg_catalog.set_config('deepfabric.target_db', :'expected_database', true);
SELECT pg_catalog.set_config('deepfabric.target_revision', :'expected_revision', true);
LOCK TABLE deepfabric.allocations, deepfabric.ai_interactions, deepfabric.ai_proposals,
 deepfabric.audit_log, deepfabric.idempotency_keys, deepfabric.inventory_balances,
 deepfabric.inventory_transactions, deepfabric.line_plans, deepfabric.locations,
 deepfabric.order_exceptions, deepfabric.order_lines, deepfabric.orders, deepfabric.receipt_events,
 deepfabric.receipts, deepfabric.shipments, deepfabric.sku_locks, deepfabric.skus,
 deepfabric.suppliers, deepfabric.supplier_skus, deepfabric.purchase_orders,
 deepfabric.purchase_order_lines, deepfabric.order_communications
 IN ACCESS EXCLUSIVE MODE;
DO $guard$
DECLARE t record; has_rows boolean;
BEGIN
 IF current_database() <> current_setting('deepfabric.target_db')
 OR (SELECT version_num FROM deepfabric.alembic_version)
    IS DISTINCT FROM current_setting('deepfabric.target_revision') THEN
   RAISE EXCEPTION 'wrong disposable target or Alembic revision';
 END IF;
 FOR t IN SELECT tablename FROM pg_catalog.pg_tables
          WHERE schemaname = 'deepfabric' AND tablename <> 'alembic_version' LOOP
   EXECUTE format('SELECT EXISTS (SELECT 1 FROM %I.%I)', 'deepfabric', t.tablename)
     INTO has_rows;
   IF has_rows THEN RAISE EXCEPTION 'sample import stopped: application schema is not empty'; END IF;
 END LOOP;
END $guard$;
