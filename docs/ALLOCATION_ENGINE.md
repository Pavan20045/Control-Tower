# Allocation & ATP Engine

## 1. Pure Engine Rules
The engine (`app/engine/allocation.py`, `app/engine/atp.py`, `app/engine/reasons.py`) has zero DB or I/O dependencies and runs deterministically per `sku_id`:

1. **Supply Buckets per Location**:
   - `ON_HAND` bucket (`available_date = today`) if `qty > 0`.
   - `RECEIPT` buckets for `PLANNED` or `IN_TRANSIT` receipts with `qty > 0`, `available_date = max(eta_date, today)`. `RECEIVED` and `CANCELED` receipts are ignored.
   - Bucket order: `available_date` asc, `ON_HAND` before `RECEIPT`, `receipt_code` asc.
2. **Demand Order**:
   - `is_draft` asc (`False` before `True`), `priority` (`HIGH=0, MED=1, LOW=2`), `confirmed_at` asc (`None` last), `order_number` asc, `line_id` asc.
3. **Location Selection & Consumption**:
   - `open_qty == 0` -> `LinePlan(None, 0, 0, today, "Nothing left to ship")`, no allocations.
   - One location per line (no cross-location splitting).
   - If `preferred_location_id` is set, use it. Otherwise pick the location with earliest full `completion_date` (tie by `code` asc); if none complete, pick max `allocatable_qty` (tie by earliest last-used date, then `code` asc); if all 0, pick first location by `code`.
   - `promised_ship_date = completion_date` if `backordered_qty == 0` else `None`.
4. **ATP (`compute_atp_buckets`)**:
   - Confirmed-only consumption (drafts never reduce ATP).
   - Returns `[(date, cumulative_atp)]` per distinct bucket `available_date`.

---

## 2. Worked Example (1 SKU, 2 Locations, 3 Orders)

**Inputs (`today = 2026-10-10`):**
- Locations: `(1, "BOM")`, `(2, "DEL")`
- On-hand: `(sku=1, BOM, 5)`
- Receipts: `R-101` (`BOM, qty=5, eta=2026-10-12, PLANNED`), `R-102` (`DEL, qty=10, eta=2026-10-15, IN_TRANSIT`)
- Orders:
  - Line 1 (`ORD-1`, `HIGH`, `confirmed=09:00`, `open_qty=4`, `pref=None`)
  - Line 2 (`ORD-2`, `MED`, `confirmed=08:00`, `open_qty=4`, `pref=None`)
  - Line 3 (`ORD-3`, `LOW`, `confirmed=10:00`, `open_qty=5`, `pref=1`)

**Outputs:**
- **Line 1** (`HIGH` wins): `BOM`, `allocated=4`, `backordered=0`, `promised=2026-10-10`, `"Available from on-hand at BOM"` -> Allocation: `(ON_HAND, BOM, 4, 2026-10-10)`
- **Line 2** (`MED` next, `BOM` finishes `2026-10-12` < `DEL` `2026-10-15`): `BOM`, `allocated=4`, `backordered=0`, `promised=2026-10-12`, `"Waiting for inbound R-101 arriving Oct 12"` -> Allocations: `(ON_HAND, BOM, 1, 2026-10-10)`, `(RECEIPT R-101, BOM, 3, 2026-10-12)`
- **Line 3** (`LOW`, `pref=BOM`): `BOM` has 2 left on `R-101` -> `allocated=2`, `backordered=3`, `promised=None`, `"2 of 5 allocated at BOM; 3 backordered (no supply scheduled)"` -> Allocation: `(RECEIPT R-101, BOM, 2, 2026-10-12)`
