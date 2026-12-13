import type { SupervisorDashboardData } from "./supervisorApi";
import { Legend } from "./Legend";
import { UnitPicker } from "./UnitPicker";
import { BASE_COLORS, none, useChartUnit } from "./chartUtils";
import { ChartPanel } from "./ChartPanel";
import { inventoryColumns as columns, InventoryChartRow } from "./InventoryChartRow";
export function InventoryChart({
  rows,
  onSelect,
}: {
  rows: SupervisorDashboardData["charts"]["inventory"];
  onSelect: (id: number) => void;
}) {
  const { fields, selected, setChoice } = useChartUnit(rows);
  const records = rows.filter((row) => row.uom === selected);
  const max = Math.max(
    1,
    ...records.map((row) => Math.max(row.on_hand, row.reserved, row.unallocated)),
  );
  return (
    <ChartPanel
      title="Physical inventory"
      note="Reserved and unallocated quantities are portions of the physical balance."
    >
      <UnitPicker fields={fields} value={selected} onChange={setChoice} label="Inventory unit" />
      <Legend
        items={columns.map((column, i) => ({ label: column.label, color: BASE_COLORS[i] }))}
      />
      {records.length === 0
        ? none
        : records.map((row) => (
            <InventoryChartRow
              key={row.id}
              row={row}
              max={max}
              selected={selected}
              select={onSelect}
            />
          ))}
    </ChartPanel>
  );
}
