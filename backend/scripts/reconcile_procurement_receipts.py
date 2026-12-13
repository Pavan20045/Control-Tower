"""Plan (default) or apply a reviewed receipt-to-PO repair on a local database."""

import argparse
import hashlib
import json
from dataclasses import asdict
from pathlib import Path

from app.core.auth import Role, User
from app.core.database import SessionLocal, engine
from app.core.errors import DomainError
from app.services.procurement_reconciliation import apply_reconciliation, plan_reconciliation
from scripts.seed_backup import require_local_seed_target, verify_seed_target, write_seed_backup


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--po-number", required=True)
    parser.add_argument("--apply-reviewed-plan", metavar="SHA256")
    parser.add_argument("--confirm-database")
    parser.add_argument("--backup-dir", type=Path, default=Path(".seed-backups"))
    return parser.parse_args()


def main() -> None:
    args = _parse_args()
    try:
        name = require_local_seed_target(engine)
        verify_seed_target(engine, name)
        with SessionLocal() as db:
            _, plan = plan_reconciliation(db, args.po_number)
        payload = json.dumps(asdict(plan), sort_keys=True)
        digest = hashlib.sha256(payload.encode()).hexdigest()
        print(payload)
        print(f"Review digest: {digest}")
        if not args.apply_reviewed_plan or not plan.changed:
            print("No changes made.")
            return
        if args.apply_reviewed_plan != digest or args.confirm_database != name:
            raise RuntimeError("Reviewed digest or local database name did not match")
        backup = write_seed_backup(engine, name, args.backup_dir)
        print(f"Local backup saved: {backup.name}")
        with SessionLocal.begin() as db:
            applied = apply_reconciliation(
                db, plan, User("system:local-po-reconciliation", Role.SUPERVISOR)
            )
        print("PO metadata reconciled." if applied else "Already reconciled; no changes made.")
    except DomainError as error:
        raise SystemExit(error.message) from None
    except RuntimeError as error:
        raise SystemExit(str(error)) from None


if __name__ == "__main__":
    main()
