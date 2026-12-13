import type { Severity } from "../../types/api";
import type { SupervisorDashboardData } from "./supervisorApi";
import { formatNumber } from "../../utils/format";
import { Bar } from "./Bar";
import { Legend } from "./Legend";
import { SEVERITIES, severityValue, statusLabel, none } from "./chartUtils";
import { ChartPanel } from "./ChartPanel";
import dashboardStyles from "./SupervisorDashboard.module.css";
import chartStyles from "./SupervisorCharts.module.css";
const styles = { ...dashboardStyles, ...chartStyles };
export function SeverityChart({
  rows,
  onSelect,
}: {
  rows: SupervisorDashboardData["charts"]["exception_severity"];
  onSelect: (id: number | null, severity: Severity) => void;
}) {
  const totals = rows.map((row) => SEVERITIES.reduce((sum, key) => sum + row[key], 0));
  const max = Math.max(1, ...totals);
  return (
    <ChartPanel
      title="Exceptions by warehouse"
      note="Select a segment to filter open issues by warehouse and severity."
    >
      <Legend
        items={SEVERITIES.map((severity) => ({
          label: statusLabel(severity),
          color: severityValue(severity),
        }))}
      />
      {!rows.some((_, i) => totals[i] > 0)
        ? none
        : rows.map((row, i) => (
            <div className={styles.chartRow} key={row.id}>
              <span title={row.name}>{row.code}</span>
              <div className={styles.barTrack}>
                {SEVERITIES.map(
                  (severity) =>
                    row[severity] > 0 && (
                      <Bar
                        key={severity}
                        max={max}
                        value={row[severity]}
                        color={severityValue(severity)}
                        onClick={() => onSelect(row.id && row.id > 0 ? row.id : null, severity)}
                        label={`${row.code}: ${formatNumber(row[severity])} ${statusLabel(severity)} exceptions`}
                      />
                    ),
                )}
              </div>
              <span>{formatNumber(totals[i])}</span>
            </div>
          ))}
    </ChartPanel>
  );
}
