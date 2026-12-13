import type { SupervisorDashboardData } from "./supervisorApi";
import { formatNumber } from "../../utils/format";
import { Bar } from "./Bar";
import { UnitPicker } from "./UnitPicker";
import { BASE_COLORS, none, useChartUnit } from "./chartUtils";
import { ChartPanel } from "./ChartPanel";
import dashboardStyles from "./SupervisorDashboard.module.css";
import chartStyles from "./SupervisorCharts.module.css";
const styles = { ...dashboardStyles, ...chartStyles };
export function BackorderChart({
  rows,
  onSelect,
}: {
  rows: SupervisorDashboardData["charts"]["backordered_skus"];
  onSelect: (id: number) => void;
}) {
  const { fields, selected, setChoice } = useChartUnit(rows);
  const records = rows
    .filter((row) => row.uom === selected)
    .sort((a, b) => b.qty - a.qty || a.sku_code.localeCompare(b.sku_code))
    .slice(0, 8);
  const max = Math.max(1, ...records.map((row) => row.qty));
  return (
    <ChartPanel
      title="Most backordered SKUs"
      note="Ranked within the selected unit. Select a bar to filter by SKU."
    >
      <UnitPicker fields={fields} value={selected} onChange={setChoice} label="Backorder unit" />
      {records.length === 0
        ? none
        : records.map((row) => (
            <div className={styles.chartRow} key={row.sku_id}>
              <span title={row.product_name}>{row.sku_code}</span>
              <div className={styles.barTrack}>
                <Bar
                  max={max}
                  value={row.qty}
                  color={BASE_COLORS[3]}
                  onClick={() => onSelect(row.sku_id)}
                  label={row.product_name + ": " + formatNumber(row.qty) + " " + selected}
                />
              </div>
              <span>
                {formatNumber(row.qty)} {selected}
              </span>
            </div>
          ))}
    </ChartPanel>
  );
}
