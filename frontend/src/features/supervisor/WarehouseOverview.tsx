import styles from "./SupervisorDashboard.module.css";
import type { SupervisorDashboardData } from "./supervisorApi";
import { WarehouseCard } from "./WarehouseCard";
import { UnassignedWarehouse } from "./UnassignedWarehouse";
export function WarehouseOverview({
  data,
  locationId,
  select,
}: {
  data: SupervisorDashboardData;
  locationId?: number;
  select: (id: number) => void;
}) {
  return (
    <section aria-labelledby="supervisor-warehouse-heading">
      <h2 id="supervisor-warehouse-heading">Warehouse performance</h2>
      <p className={styles.muted}>
        Quantities stay separated by unit of measure. A multi-warehouse order may appear at each
        relevant site; the overview counts it only once.
      </p>
      <div className={styles.warehouseGrid}>
        {data.warehouse_rows.map((warehouse) => (
          <WarehouseCard
            key={warehouse.id}
            warehouse={warehouse}
            selected={locationId === warehouse.id}
            onSelect={() => select(warehouse.id)}
          />
        ))}
        {!data.warehouse_rows.length && <p>No matching warehouses.</p>}
        <UnassignedWarehouse unassigned={data.unassigned} />
      </div>
    </section>
  );
}
