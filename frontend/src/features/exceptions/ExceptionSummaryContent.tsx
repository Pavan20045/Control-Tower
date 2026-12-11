import type { ExceptionSummary, StructuredRecommendation } from "../../types/api";

function formatLongDate(iso: string | null | undefined): string {
  if (!iso || iso === "Unavailable — insufficient supply") {
    return "Not yet determined";
  }
  const parts = iso.slice(0, 10).split("-");
  if (parts.length !== 3) return iso;
  const d = new Date(Date.UTC(Number(parts[0]), Number(parts[1]) - 1, Number(parts[2])));
  return new Intl.DateTimeFormat("en-GB", {
    day: "numeric",
    month: "long",
    year: "numeric",
    timeZone: "UTC",
  }).format(d);
}

export function ExceptionSummaryContent({
  summary,
  isPlanner = false,
  onSelectAction,
}: {
  summary: ExceptionSummary;
  isPlanner?: boolean;
  onSelectAction?: (rec: StructuredRecommendation) => void;
}) {
  const header = summary.header;
  const lines = summary.fulfillment_lines ?? [];
  const excs = summary.active_exceptions ?? [];

  return (
    <div
      style={{
        display: "flex",
        flexDirection: "column",
        gap: "1rem",
        maxHeight: "70vh",
        overflowY: "auto",
      }}
    >
      {header && (
        <section
          aria-label="Summary Header"
          style={{
            padding: "0.75rem",
            background: "var(--surface-subtle, #f8fafc)",
            borderRadius: 6,
          }}
        >
          <div>
            <strong>Order:</strong> {header.order_number} | <strong>Customer:</strong>{" "}
            {header.customer_name}
          </div>
          <div>
            <strong>Product(s):</strong> {header.products.join(", ")}
          </div>
          <div>
            <strong>Priority:</strong> {header.priority} | <strong>Status:</strong> {header.status}
          </div>
        </section>
      )}

      <section aria-label="What Happened">
        <h3 style={{ margin: "0 0 0.25rem" }}>What Happened</h3>
        <p style={{ margin: 0, whiteSpace: "pre-line" }}>{summary.what_happened}</p>
      </section>

      {lines.length > 0 && (
        <section aria-label="Current Fulfillment Plan">
          <h3 style={{ margin: "0 0 0.5rem" }}>Current Fulfillment Plan</h3>
          {lines.map((ln) => (
            <div key={ln.sku_code} style={{ marginBottom: "0.75rem" }}>
              <strong>
                {ln.product_name} ({ln.sku_code})
              </strong>
              <table style={{ width: "100%", borderCollapse: "collapse", marginTop: "0.25rem" }}>
                <tbody>
                  <tr>
                    <td>Requested quantity</td>
                    <td>{ln.requested_qty} units</td>
                  </tr>
                  {ln.shipped_qty > 0 && (
                    <tr>
                      <td>Shipped quantity</td>
                      <td>{ln.shipped_qty} units</td>
                    </tr>
                  )}
                  <tr>
                    <td>On-hand allocated</td>
                    <td>{ln.on_hand_allocated_qty} units</td>
                  </tr>
                  <tr>
                    <td>Inbound allocated</td>
                    <td>{ln.inbound_allocated_qty} units</td>
                  </tr>
                  <tr>
                    <td>Total allocated</td>
                    <td>{ln.total_allocated_qty} units</td>
                  </tr>
                  <tr>
                    <td>Backordered</td>
                    <td
                      style={{
                        color: ln.backordered_qty > 0 ? "var(--color-danger, #dc2626)" : "inherit",
                        fontWeight: ln.backordered_qty > 0 ? 600 : 400,
                      }}
                    >
                      {ln.backordered_qty} units
                    </td>
                  </tr>
                  <tr>
                    <td>Fulfillment location</td>
                    <td>{ln.planned_location}</td>
                  </tr>
                  {ln.receipt_codes.length > 0 && (
                    <tr>
                      <td>Inbound receipt(s)</td>
                      <td>{ln.receipt_codes.join(", ")}</td>
                    </tr>
                  )}
                  {ln.expected_arrival_dates.length > 0 && (
                    <tr>
                      <td>Expected inbound arrival</td>
                      <td>{ln.expected_arrival_dates.map((d) => formatLongDate(d)).join(", ")}</td>
                    </tr>
                  )}
                  <tr>
                    <td>Requested ship date</td>
                    <td>
                      {ln.requested_ship_date
                        ? formatLongDate(ln.requested_ship_date)
                        : "Not specified"}
                    </td>
                  </tr>
                  <tr>
                    <td>Full-order ship date</td>
                    <td>{formatLongDate(ln.calculated_promised_ship_date)}</td>
                  </tr>
                  {ln.effective_promised_ship_date !== ln.calculated_promised_ship_date && (
                    <tr>
                      <td>Effective promised date</td>
                      <td>{formatLongDate(ln.effective_promised_ship_date)}</td>
                    </tr>
                  )}
                </tbody>
              </table>

              <div aria-label="Fulfillment Breakdown" style={{ marginTop: "0.5rem" }}>
                <div
                  style={{
                    display: "flex",
                    height: 10,
                    borderRadius: 4,
                    overflow: "hidden",
                    background: "#e2e8f0",
                  }}
                >
                  {ln.on_hand_pct > 0 && (
                    <div style={{ width: `${ln.on_hand_pct}%`, background: "#16a34a" }} />
                  )}
                  {ln.inbound_pct > 0 && (
                    <div style={{ width: `${ln.inbound_pct}%`, background: "#2563eb" }} />
                  )}
                  {ln.backordered_pct > 0 && (
                    <div style={{ width: `${ln.backordered_pct}%`, background: "#dc2626" }} />
                  )}
                </div>
                <small>
                  On-hand: {ln.on_hand_allocated_qty} ({ln.on_hand_pct}%) | Inbound:{" "}
                  {ln.inbound_allocated_qty} ({ln.inbound_pct}%) | Backordered: {ln.backordered_qty}{" "}
                  ({ln.backordered_pct}%)
                </small>
              </div>
            </div>
          ))}
        </section>
      )}

      {excs.length > 0 && (
        <section aria-label="Active Exceptions">
          <h3 style={{ margin: "0 0 0.25rem" }}>Active Exceptions</h3>
          <ul style={{ margin: 0, paddingInlineStart: "1.25rem" }}>
            {excs.map((ex, idx) => (
              <li key={idx}>
                <strong>{ex.label}</strong> ({ex.severity}): {ex.message}
              </li>
            ))}
          </ul>
        </section>
      )}

      <section aria-label="Recommended Actions">
        <h3 style={{ margin: "0 0 0.5rem" }}>Recommended Actions</h3>
        {summary.recommendations && summary.recommendations.length > 0 ? (
          <div style={{ display: "flex", flexDirection: "column", gap: "0.5rem" }}>
            {summary.recommendations.map((rec, i) => (
              <div
                key={i}
                style={{
                  border: "1px solid var(--border-subtle, #e2e8f0)",
                  borderRadius: 6,
                  padding: "0.65rem",
                  background: "var(--surface-card, #ffffff)",
                }}
              >
                <div style={{ display: "flex", justifyContent: "space-between", gap: "0.5rem" }}>
                  <strong>{rec.title}</strong>
                  <span style={{ fontSize: "0.75rem", color: "var(--text-muted, #64748b)" }}>
                    {rec.category}
                  </span>
                </div>
                <p style={{ margin: "0.25rem 0", fontSize: "0.9rem" }}>{rec.explanation}</p>
                <div style={{ fontSize: "0.8rem", color: "var(--text-muted, #64748b)" }}>
                  <div>Benefit: {rec.expected_benefit}</div>
                  <div>Limitations: {rec.limitations}</div>
                </div>
                <div style={{ marginTop: "0.5rem" }}>
                  {rec.category === "EXECUTABLE" && isPlanner && onSelectAction && (
                    <button type="button" onClick={() => onSelectAction(rec)}>
                      Review and Apply Action
                    </button>
                  )}
                  {rec.category === "NEEDS_INFO" && isPlanner && onSelectAction && (
                    <button type="button" onClick={() => onSelectAction(rec)}>
                      Provide Details
                    </button>
                  )}
                  {rec.category === "ADVISORY_ONLY" && (
                    <button type="button" disabled>
                      Manual Action Required
                    </button>
                  )}
                  {rec.category === "UNAVAILABLE" && (
                    <button type="button" disabled title={rec.unavailable_reason ?? undefined}>
                      Currently Unavailable
                      {rec.unavailable_reason ? ` (${rec.unavailable_reason})` : ""}
                    </button>
                  )}
                </div>
              </div>
            ))}
          </div>
        ) : (
          <ol style={{ margin: 0, paddingInlineStart: "1.25rem" }}>
            {summary.next_best_actions.map((act, i) => (
              <li key={i}>{act}</li>
            ))}
          </ol>
        )}
      </section>

      <p style={{ margin: 0, fontSize: "0.85rem", color: "var(--text-muted, #64748b)" }}>
        Advisory only — recommendations do not modify orders, inventory, or allocations.
      </p>
    </div>
  );
}
