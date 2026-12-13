import { Link } from "react-router-dom";
import { formatNumber } from "../../utils/format";
import type { WarehouseSummary } from "./supervisorApi";
import styles from "./SupervisorDashboard.module.css";
export function WarehouseStockDetails({
  warehouse,
  selected,
}: {
  warehouse: WarehouseSummary;
  selected: boolean;
}) {
  return (
    <details open={selected || undefined}>
      <summary>Physical inventory breakdown</summary>
      {warehouse.inventory_by_uom.length ? (
        <div className={styles.dataScroll}>
          <table className={styles.detailTable}>
            <thead>
              <tr>
                <th>Unit of measure</th>
                <th>On-hand</th>
                <th>Reserved</th>
                <th>Unallocated</th>
              </tr>
            </thead>
            <tbody>
              {warehouse.inventory_by_uom.map((entry) => (
                <tr key={entry.uom}>
                  <th scope="row">{entry.uom}</th>
                  <td>{formatNumber(entry.on_hand)}</td>
                  <td>{formatNumber(entry.reserved)}</td>
                  <td>{formatNumber(entry.unallocated)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <p className={styles.muted}>No physical inventory for these filters.</p>
      )}
      <p>
        <Link to={"/locations/" + warehouse.id}>Open warehouse details</Link>
      </p>
    </details>
  );
}
