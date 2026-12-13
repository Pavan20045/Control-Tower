import { AuditFieldChanges } from "./AuditFieldChanges";
import { buildDiffRows } from "./auditPresentation";

interface Props {
  before: Record<string, unknown> | null;
  after: Record<string, unknown> | null;
  hasShipmentLines: boolean;
  isAdverse: boolean;
  showUnchanged: boolean;
  setShowUnchanged: (value: boolean) => void;
}
export function AuditDiffTable({
  before,
  after,
  hasShipmentLines,
  isAdverse,
  showUnchanged,
  setShowUnchanged,
}: Props) {
  const diffRows = buildDiffRows(before, after, showUnchanged).filter(
    (row) => !hasShipmentLines || row.key !== "shipment_lines",
  );
  return (
    <div>
      <div
        style={{
          display: "flex",
          justifyContent: "space-between",
          alignItems: "center",
          marginBottom: "0.35rem",
        }}
      >
        <strong>Changes Made</strong>
        <label style={{ fontSize: "0.85rem" }}>
          <input
            type="checkbox"
            checked={showUnchanged}
            onChange={(e) => setShowUnchanged(e.target.checked)}
          />{" "}
          Show Unchanged Fields
        </label>
      </div>
      {diffRows.length === 0 ? (
        <p style={{ margin: 0 }}>No field changes recorded.</p>
      ) : (
        <AuditFieldChanges rows={diffRows} isAdverse={isAdverse} />
      )}
    </div>
  );
}
