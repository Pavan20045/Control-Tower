import { useState } from "react";
import type { SupervisorDashboardData } from "./supervisorApi";
import { formatNumber, formatDateOnly } from "../../utils/format";
import { historySeries } from "./historySeries";
import { none, useChartUnit } from "./chartUtils";
import { ChartPanel } from "./ChartPanel";
import { HistoryPlot } from "./HistoryPlot";
import { HistoryDataTable } from "./HistoryDataTable";
import { UnitPicker } from "./UnitPicker";
import { Legend } from "./Legend";
import styles from "./SupervisorDashboard.module.css";
export function HistoryChart({ rows }: { rows: SupervisorDashboardData["charts"]["history"] }) {
  const { fields, selected, setChoice } = useChartUnit(rows);
  const [active, setActive] = useState<string | null>(null);
  const records = rows
    .filter((row) => row.uom === selected)
    .sort((a, b) => a.date.localeCompare(b.date));
  const activeRow = records.find((row) => row.date === active);
  return (
    <ChartPanel
      title="Shipment and inventory movement"
      note="Actual posted activity on days with records. Shipment amounts also appear within inventory out; do not add the series together."
    >
      <UnitPicker fields={fields} value={selected} onChange={setChoice} label="Movement unit" />
      <Legend items={historySeries.map(({ label, color }) => ({ label, color }))} />
      {records.length === 0 ? (
        none
      ) : (
        <>
          <HistoryPlot
            records={records}
            selected={selected}
            active={active}
            setActive={setActive}
          />
          {activeRow && (
            <p className={styles.muted} role="status">
              {formatDateOnly(activeRow.date)}:{" "}
              {historySeries
                .map((series) => series.label + " " + formatNumber(activeRow[series.key]))
                .join(" · ")}{" "}
              {selected}
            </p>
          )}
          <HistoryDataTable records={records} selected={selected} />
        </>
      )}
    </ChartPanel>
  );
}
