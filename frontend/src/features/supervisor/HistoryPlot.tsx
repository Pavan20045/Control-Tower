import type { SupervisorDashboardData } from "./supervisorApi";
import { formatNumber, formatDateOnly } from "../../utils/format";
import { historySeries } from "./historySeries";
import styles from "./SupervisorCharts.module.css";
import { HistorySeriesPlot } from "./HistorySeriesPlot";
export function HistoryPlot({
  records,
  selected,
  active,
  setActive,
}: {
  records: SupervisorDashboardData["charts"]["history"];
  selected: string;
  active: string | null;
  setActive: (value: string) => void;
}) {
  const max = Math.max(
    1,
    ...records.map((row) => Math.max(row.shipped_qty, row.inventory_in, row.inventory_out)),
  );
  const times = records.map((row) => Date.parse(row.date));
  const firstDay = times[0] ?? 0;
  const lastDay = times.at(-1) ?? firstDay;
  const x = (i: number) =>
    lastDay === firstDay ? 200 : 42 + (330 * (times[i] - firstDay)) / (lastDay - firstDay);
  const y = (n: number) => 134 - 106 * (n / max);
  return (
    <svg
      className={styles.historyChart}
      viewBox="0 0 405 165"
      role="group"
      aria-label={"Shipment and inventory line chart in " + selected}
    >
      {[0, max / 2, max].map((tick) => (
        <g key={tick}>
          <line x1={42} x2={372} y1={y(tick)} y2={y(tick)} className={styles.gridLine} />
          <text x={39} y={y(tick) + 3} textAnchor="end">
            {formatNumber(tick)}
          </text>
        </g>
      ))}
      {historySeries.map((series) => (
        <HistorySeriesPlot
          key={series.key}
          series={series}
          records={records}
          selected={selected}
          active={active}
          setActive={setActive}
          x={x}
          y={y}
        />
      ))}
      <text x={42} y={155}>
        {formatDateOnly(records[0].date)}
      </text>
      {records.length > 1 && (
        <text x={372} y={155} textAnchor="end">
          {formatDateOnly(records[records.length - 1].date)}
        </text>
      )}
    </svg>
  );
}
