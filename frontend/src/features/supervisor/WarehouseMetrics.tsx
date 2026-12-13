import { formatNumber } from "../../utils/format";
import type { WarehouseSummary } from "./supervisorApi";
import styles from "./SupervisorDashboard.module.css";
import { QuantityDisplay } from "./QuantityDisplay";
import { RiskSummary } from "./RiskSummary";
export function WarehouseMetrics({ warehouse }: { warehouse: WarehouseSummary }) {
  return (
    <dl className={styles.warehouseStats}>
      <dt>Stocked SKUs</dt>
      <dd>{formatNumber(warehouse.stocked_skus)}</dd>
      <dt>Expected inbound supply</dt>
      <dd>
        <QuantityDisplay items={warehouse.inbound_by_uom} />
      </dd>
      <dt>Outstanding demand</dt>
      <dd>
        <QuantityDisplay items={warehouse.outstanding_by_uom} />
      </dd>
      <dt>Backordered demand</dt>
      <dd>
        <QuantityDisplay items={warehouse.backordered_by_uom} />
      </dd>
      <dt>Fully / partially ready</dt>
      <dd>
        {formatNumber(warehouse.ready_full)} / {formatNumber(warehouse.ready_partial)}
      </dd>
      <dt>Delayed / canceled receipts</dt>
      <dd>
        {formatNumber(warehouse.delayed_receipts)} / {formatNumber(warehouse.canceled_receipts)}
      </dd>
      <dt>Open exceptions</dt>
      <dd>
        <RiskSummary counts={warehouse.exceptions_by_severity} />
      </dd>
      <dt>Highest active risk</dt>
      <dd>{warehouse.highest_risk === null ? "—" : formatNumber(warehouse.highest_risk)}</dd>
    </dl>
  );
}
