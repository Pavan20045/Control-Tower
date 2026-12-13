import { Link } from "react-router-dom";
import type { Severity } from "../../types/api";
import type { SupervisorDashboardData } from "./supervisorApi";
import { formatNumber } from "../../utils/format";
import { Bar } from "./Bar";
import { ChartPanel } from "./ChartPanel";
import { SeverityChart } from "./SeverityChart";
import { InventoryChart } from "./InventoryChart";
import { BackorderChart } from "./BackorderChart";
import { StatusDonut } from "./StatusDonut";
import { HistoryChart } from "./HistoryChart";
import { BASE_COLORS, none, statusLabel } from "./chartUtils";
import dashboardStyles from "./SupervisorDashboard.module.css";
import chartStyles from "./SupervisorCharts.module.css";
const styles = { ...dashboardStyles, ...chartStyles };
export function SupervisorCharts({
  charts,
  onWarehouse,
  onSeverity,
  onSku,
}: {
  charts: SupervisorDashboardData["charts"];
  onWarehouse: (warehouse: number) => void;
  onSeverity: (id: number | null, severity: Severity) => void;
  onSku: (sku: number) => void;
}) {
  const readyMax = Math.max(1, ...charts.dispatch_readiness.map((row) => row.count));
  return (
    <div className={styles.chartGrid}>
      <SeverityChart rows={charts.exception_severity} onSelect={onSeverity} />
      <InventoryChart rows={charts.inventory} onSelect={onWarehouse} />
      <BackorderChart rows={charts.backordered_skus} onSelect={onSku} />
      <StatusDonut rows={charts.fulfillment_status} />
      <ChartPanel
        title="Dispatch readiness"
        note="Readiness is based on physically available allocated stock."
      >
        {charts.dispatch_readiness.length === 0
          ? none
          : charts.dispatch_readiness.map((row, i) => (
              <div className={styles.chartRow} key={row.status}>
                <span>{statusLabel(row.status)}</span>
                <div className={styles.barTrack}>
                  <Bar
                    value={row.count}
                    max={readyMax}
                    color={BASE_COLORS[i % BASE_COLORS.length]}
                    label={statusLabel(row.status) + ": " + formatNumber(row.count) + " orders"}
                  />
                </div>
                <span>{formatNumber(row.count)}</span>
              </div>
            ))}
        <p>
          <Link to="/supply?tab=outbound">Open Outbound</Link>
        </p>
      </ChartPanel>
      <HistoryChart rows={charts.history} />
    </div>
  );
}
