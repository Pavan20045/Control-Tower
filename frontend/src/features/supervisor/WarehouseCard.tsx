import styles from "./SupervisorDashboard.module.css";
import type { WarehouseSummary } from "./supervisorApi";
import { WarehouseStockDetails } from "./WarehouseStockDetails";
import { WarehouseMetrics } from "./WarehouseMetrics";
export function WarehouseCard({
  warehouse,
  selected,
  onSelect,
}: {
  warehouse: WarehouseSummary;
  selected: boolean;
  onSelect: () => void;
}) {
  return (
    <article className={styles.panel}>
      <div className={styles.sectionHeading}>
        <h3>
          {warehouse.name} ({warehouse.code})
        </h3>
        {!selected && (
          <button type="button" onClick={onSelect}>
            Filter to {warehouse.code}
          </button>
        )}
      </div>
      <WarehouseMetrics warehouse={warehouse} />
      <WarehouseStockDetails warehouse={warehouse} selected={selected} />
    </article>
  );
}
