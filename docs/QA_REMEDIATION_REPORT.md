# Final QA Remediation Report

## A. Confirmed Defect Resolution

| Bug ID | Original Issue | Confirmed Root Cause | Fix Implemented | Final Status |
| --- | --- | --- | --- | --- |
| BUG-001 | `OrderDetailPage` bypassed shipment preview & confirmation | Direct `shipOrder` / `splitShipment` calls with hardcoded reason | Replaced with `SplitShipmentDialog` (`Confirm and Ship`, breakdown table, warning, `409` recovery) | FIXED (automated tests PASS; browser NOT EXECUTED) |
| BUG-002 | Horizontal overflow at 390px viewport | `.nav` in `AppHeader.module.css` lacked `flex-wrap: wrap` | Added `flex-wrap: wrap` to `.nav` and `overflow-x: clip` to `body` | FIXED (automated tests PASS; browser NOT EXECUTED) |
| BUG-003 | Orders page missing exception & date-range filters | `OrdersListPage.tsx` wired query params but omitted UI controls | Added `Exception Type`, `Date Field`, `From Date`, `To Date`, and `Clear Filters` | FIXED (automated tests PASS; browser NOT EXECUTED) |
| BUG-004 | Overdue receipt presentation | Engine clamps overdue availability to `today` | Preserved engine clamping; documented unconfirmed arrival semantics | DOCUMENTED / PRESERVED |
| BUG-005 | Internal IDs & raw timestamps | Hardcoded `orderVersion={1}` & raw JSON in dialogs/audit | Live `order.version` fetching, business identifiers, `DD Month YYYY` formatting, inline audit diffs | FIXED (automated tests PASS; browser NOT EXECUTED) |

## B. Test Execution Summary
- **Backend (`pytest` against MySQL `scp_test`)**: `110/110` PASSED (`ruff check`, `ruff format --check`, `mypy` PASSED).
- **Frontend (`vitest`, `eslint`, `prettier --check`, `tsc -b && vite build`)**: `23/23` PASSED.
- **Live AI (`openai` / `gemini-3.5-flash-lite`)**: PASSED on `O-2001`, `O-2004`, `O-3002`, `O-4003`, `O-5001`, `O-6001`, `O-7001`, `O-8001`.
- **Browser E2E & Screenshots**: NOT EXECUTED.
