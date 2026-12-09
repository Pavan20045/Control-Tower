# 5-Minute Demo Script (Using Seed Data)

1. **Seed**: Run `Push-Location backend; .\.venv\Scripts\python -m scripts.seed; Pop-Location`.
2. **Competing Demand**: Open `/orders` -> inspect `ORD-001` (MED) vs `ORD-002` (HIGH) competing for `SKU-001` at `NJ`; `ORD-002` gets full 8 units, `ORD-001` gets 2 + 6 backordered.
3. **Delayed Receipt**: Inspect `ORD-006` (`SKU-012`), which shows `LATE_PROMISE` and `DELAYED_RECEIPT` because `R-102` slipped from day +2 to day +6.
4. **Canceled Receipt**: Inspect `ORD-007` (`SKU-007`), which has `CANCELED_RECEIPT` after `R-103` was canceled.
5. **Planner Action**: On `ORD-001`, click **Override Date** or **Reassign** (with reason) and observe `audit_log` + updated promise.
6. **AI Proposal**: Call `POST /api/v1/ai/proposals` with `"R-102 slips by 2 days"` -> inspect dry-run `preview` -> call `POST /api/v1/ai/proposals/{id}/confirm` -> verify `audit_log` entry `"AI proposal #<id>: ..."`.
