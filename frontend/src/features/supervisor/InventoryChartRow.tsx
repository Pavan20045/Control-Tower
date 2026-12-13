import { Bar } from "./Bar";
import { formatNumber } from "../../utils/format";
import { BASE_COLORS } from "./chartUtils";
import type { SupervisorDashboardData } from "./supervisorApi";
import dashboardStyles from "./SupervisorDashboard.module.css";
import chartStyles from "./SupervisorCharts.module.css";

const styles = { ...dashboardStyles, ...chartStyles };
type InventoryRow = SupervisorDashboardData["charts"]["inventory"][number];
export const inventoryColumns = [
  { key: "on_hand", label: "On hand" },
  { key: "reserved", label: "Reserved" },
  { key: "unallocated", label: "Unallocated" },
] as const;
export function InventoryChartRow({
  row,
  max,
  selected,
  select,
}: {
  row: InventoryRow;
  max: number;
  selected: string;
  select: (id: number) => void;
}) {
  return (
    <div className={styles.inventoryRow} key={row.id}>
      <strong>{row.code}</strong>
      <div className={styles.inventoryBars}>
        {inventoryColumns.map((column, i) => (
          <div key={column.key} className={styles.stockSeries}>
            <div className={styles.barTrack}>
              {row[column.key] > 0 && (
                <Bar
                  value={row[column.key]}
                  max={max}
                  color={BASE_COLORS[i]}
                  onClick={() => select(row.id)}
                  label={
                    row.code +
                    " " +
                    column.label +
                    ": " +
                    formatNumber(row[column.key]) +
                    " " +
                    selected
                  }
                />
              )}
            </div>
            <span>
              {formatNumber(row[column.key])} {selected}
            </span>
          </div>
        ))}
      </div>
    </div>
  );
}
