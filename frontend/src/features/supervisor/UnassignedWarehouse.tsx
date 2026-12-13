import styles from "./SupervisorDashboard.module.css";
import { QuantityDisplay } from "./QuantityDisplay";
import { RiskSummary } from "./RiskSummary";
import { SEVERITIES } from "./chartUtils";
import type { SupervisorDashboardData } from "./supervisorApi";
export function UnassignedWarehouse({
  unassigned,
}: {
  unassigned: SupervisorDashboardData["unassigned"];
}) {
  const hasUnassigned =
    unassigned.outstanding_by_uom.length ||
    unassigned.backordered_by_uom.length ||
    SEVERITIES.some((key) => unassigned.exceptions_by_severity[key] > 0);
  if (!hasUnassigned) return null;
  return (
    <article className={styles.panel}>
      <h3>No warehouse assignment</h3>
      <dl className={styles.warehouseStats}>
        <dt>Outstanding demand</dt>
        <dd>
          <QuantityDisplay items={unassigned.outstanding_by_uom} />
        </dd>
        <dt>Backordered demand</dt>
        <dd>
          <QuantityDisplay items={unassigned.backordered_by_uom} />
        </dd>
        <dt>Open exceptions</dt>
        <dd>
          <RiskSummary counts={unassigned.exceptions_by_severity} />
        </dd>
      </dl>
    </article>
  );
}
