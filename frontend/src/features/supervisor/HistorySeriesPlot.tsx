import type { SupervisorDashboardData } from "./supervisorApi";
import { formatNumber, formatDateOnly } from "../../utils/format";
import { historySeries } from "./historySeries";

type Props = {
  records: SupervisorDashboardData["charts"]["history"];
  series: (typeof historySeries)[number];
  selected: string;
  active: string | null;
  setActive: (value: string) => void;
  x: (i: number) => number;
  y: (n: number) => number;
};
export function HistorySeriesPlot({ records, series, selected, active, setActive, x, y }: Props) {
  const { key, color, label } = series;
  return (
    <g key={key}>
      <polyline
        points={records.map((row, i) => x(i) + "," + y(row[key])).join(" ")}
        fill="none"
        stroke={color}
        strokeWidth={2.5}
      />
      {records.map((row, i) => (
        <circle
          key={row.date}
          cx={x(i)}
          cy={y(row[key])}
          r={active === row.date ? 5 : 3.8}
          fill={color}
          onMouseEnter={() => setActive(row.date)}
          onClick={() => setActive(row.date)}
        >
          <title>
            {formatDateOnly(row.date)} · {label}: {formatNumber(row[key])} {selected}
          </title>
        </circle>
      ))}
    </g>
  );
}
