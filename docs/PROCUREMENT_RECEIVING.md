# Purchase order receiving and repair

PO confirmation creates one linked inbound receipt per confirmed line. The receipt keeps its original confirmed quantity, cumulative received quantity and remaining quantity. The existing Inbound Receive operation accepts an optional positive quantity. Omit it to receive the remainder. A receipt remains in transit until the full confirmed quantity is received or its unreceived remainder is canceled. Received units and unreceived supplier supply are tracked separately.

Each new receipt movement locks the covered SKUs in ascending order, checks the current receipt version and quantity, and records the receipt event, inventory movement, PO progress and audit changes in the same transaction. Reuse the original idempotency key for a network retry. Use a fresh key and current receipt version for the next delivery. No events or physical stock are reversed by canceling a PO.

A fully received PO cannot be canceled. A partially received PO can cancel only unreceived units with an explicit reason. Historical credited quantities remain visible. Compare the received and canceled units separately when reading a canceled PO.

## Local metadata reconciliation

The migration adds receiving-tracking fields. It does not post new stock or bulk-correct historical PO state. For a legacy PO whose linked receipt was received under an older version, inspect the plan on a restored **disposable** local database from `backend/`:

```bash
python -m scripts.reconcile_procurement_receipts --po-number PO-1001
```

Dry-run is the default. The command requires agreement between the receipt quantity and status, receipt events, and the append-only inventory ledger for the same receipt, SKU and location. It rejects ambiguous links, unproven quantities and historical cancellation conflicts instead of guessing. Review the output and its digest. To apply only that reviewed plan, use:

```bash
python -m scripts.reconcile_procurement_receipts \
  --po-number PO-1001 \
  --apply-reviewed-plan <reviewed-SHA256> \
  --confirm-database <exact-disposable-database-name>
```

Use an idle local database: stop other writers for the backup and repair. The apply path takes a native logical backup, reacquires row locks, rechecks the plan and updates PO status, version and line metadata in one transaction with an audit entry. It creates **no** receipt event, on-hand inventory change, inventory movement or allocation recomputation. A repeat is a no-op. The command refuses hosted connections and fails if a native backup cannot be written. Keep dumps private.

## Deployment and rollback considerations

Apply and test the additive migration on a restore before running the new API. Old code cannot account for partially received stock; do not run the old receipt writer after partial receipts have been recorded. Preserve the receiving history and ledger. A database downgrade or restore requires a separate reviewed recovery plan; never use it as a routine rollback on a nonempty operational database. A historical canceled PO with conflicting receiving evidence needs explicit review rather than silently changing the state recorded by the original cancellation.
