import { useState } from "react";
import type { SupervisorDashboardData } from "./supervisorApi";
import { formatNumber } from "../../utils/format";
import { BASE_COLORS, none, statusLabel } from "./chartUtils";
import { ChartPanel } from "./ChartPanel";
import dashboardStyles from "./SupervisorDashboard.module.css";
import chartStyles from "./SupervisorCharts.module.css";
const styles = { ...dashboardStyles, ...chartStyles };
type StatusRows = SupervisorDashboardData["charts"]["fulfillment_status"];

function donutSegments(rows: StatusRows) {
  const segments = rows.filter((row) => row.count > 0);
  const total = segments.reduce((sum, row) => sum + row.count, 0);
  let angle = 0;
  const stops = segments.map((row, i) => {
    const from = angle;
    angle += (row.count / total) * 360;
    return BASE_COLORS[i % BASE_COLORS.length] + " " + from + "deg " + angle + "deg";
  });
  return { segments, total, stops };
}
export function StatusDonut({ rows }: { rows: StatusRows }) {
  const [visible, setVisible] = useState<string | null>(null);
  const { segments, total, stops } = donutSegments(rows);
  const active = segments.find((row) => row.status === visible);
  return (
    <ChartPanel
      title="Order fulfillment status"
      note="Select a status to see its share of matched orders."
    >
      {total === 0 ? (
        none
      ) : (
        <div className={styles.donutRow}>
          <div
            className={styles.donut}
            style={{ background: "conic-gradient(" + stops.join(",") + ")" }}
            aria-label="Fulfillment status chart"
          >
            <div>
              <strong>{formatNumber(active?.count ?? total)}</strong>
              <span>
                {active
                  ? Math.round((active.count * 100) / total) + "% · " + statusLabel(active.status)
                  : "orders"}
              </span>
            </div>
          </div>
          <ul className={styles.donutLegend}>
            {segments.map((row, i) => (
              <li key={row.status}>
                <button
                  type="button"
                  aria-pressed={visible === row.status}
                  onClick={() => setVisible(visible === row.status ? null : row.status)}
                >
                  <i
                    style={{ background: BASE_COLORS[i % BASE_COLORS.length] }}
                    aria-hidden="true"
                  />
                  {statusLabel(row.status)}: {formatNumber(row.count)}
                </button>
              </li>
            ))}
          </ul>
        </div>
      )}
    </ChartPanel>
  );
}
