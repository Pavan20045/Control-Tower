import { formatNumber } from "../../utils/format";
import type { SupervisorDashboardData } from "./supervisorApi";
import styles from "./SupervisorDashboard.module.css";
import { QuantityDisplay } from "./QuantityDisplay";
export function SupervisorKpis({ kpis }: { kpis: SupervisorDashboardData["kpis"] }) {
  const counts = [
    ["Total warehouses", kpis.total_warehouses],
    ["Active customer orders", kpis.active_orders],
    ["Affected customer orders", kpis.affected_orders],
    ["Orders ready for dispatch", kpis.ready_orders],
    ["Partially shipped orders", kpis.partially_shipped_orders],
    ["Completed shipments", kpis.completed_shipments],
  ] as const;
  return (
    <div className={styles.kpiGrid}>
      {counts.map(([label, value]) => (
        <article className={styles.kpi} key={label}>
          <span>{label}</span>
          <strong>{formatNumber(value)}</strong>
        </article>
      ))}
      <article className={styles.kpi}>
        <span>Critical / high exceptions</span>
        <strong className={styles.critical}>
          {formatNumber(kpis.critical_exceptions)} / {formatNumber(kpis.high_exceptions)}
        </strong>
      </article>
      <article className={styles.kpi}>
        <span>Delayed / overdue receipts</span>
        <strong>
          {formatNumber(kpis.delayed_receipts)} / {formatNumber(kpis.overdue_receipts)}
        </strong>
      </article>
      <article className={styles.kpi}>
        <span>Backordered demand</span>
        <QuantityDisplay items={kpis.backordered_by_uom} />
      </article>
    </div>
  );
}
