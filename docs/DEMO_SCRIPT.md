# 5-Minute Demo Script (Sample Dataset)

Run `python -m scripts.seed` from `backend/` first.

1. **Competing Demand (Priority & Tie-Break)**
   - Open `O-2002` (HIGH, SKU-1004): allocated 6 from BOM on-hand, promised `T`, no exceptions.
   - Open `O-2001` (MED, SKU-1004): allocated 4 on-hand + 2 from `R-101`, promised `T+5`, `LATE_PROMISE`.
   - Open `O-3001` vs `O-3002` (both MED, SKU-1011): `O-3001` confirmed first gets 3; `O-3002` gets 1 + 2 backordered (`BACKORDER`).

2. **Delayed & Overdue Receipts**
   - Open `O-5001` (SKU-1008): planned at DEL, allocated 20 from `R-102` (delayed from `T+6` to `T+16`), `LATE_PROMISE` + `DELAYED_RECEIPT`.
   - Open `O-6001` (SKU-1013): planned at DEL, allocated 8 on-hand + 7 from overdue `R-104` (`T-3`), `DELAYED_RECEIPT`.

3. **Canceled Receipt & Planner Action**
   - Open `O-4003` (HIGH, SKU-1007): 1 allocated, 11 backordered after `R-103` canceled (`CANCELED_RECEIPT`, `HIGH_PRIORITY_SHORTAGE`, `BACKORDER`, `LATE_PROMISE`).
   - On `/exceptions`, click **Explain** on `O-4003` to view the advisory AI Exception Summary.

4. **AI Proposal Preview & Confirm**
   - On `/ai`, enter `"move order O-5002 to BOM"` or `"R-102 slips by 2 days"`, click **Generate Proposal**, inspect the before/after preview, and **Confirm** (or **Reject**).
