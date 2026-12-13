import type { ShipmentAuditLine } from "./auditPresentation";
import styles from "../../pages/AuditLogPage.module.css";

interface Props {
  shipmentLines: ShipmentAuditLine[];
}
export function AuditShipmentTable({ shipmentLines }: Props) {
  return (
    <div>
      <strong>Recorded dispatch</strong>
      <div className={styles.tableWrap}>
        <table className={styles.diffTable}>
          <caption>Shipment quantities</caption>
          <thead>
            <tr>
              <th scope="col">Product</th>
              <th scope="col">Warehouse</th>
              <th scope="col">Dispatched</th>
              <th scope="col">Shipped before</th>
              <th scope="col">Shipped after</th>
              <th scope="col">Outstanding</th>
            </tr>
          </thead>
          <tbody>
            {shipmentLines.map((line, index) => (
              <tr key={line.sku_code + ":" + line.warehouse_code + ":" + index}>
                <td>
                  {line.product_name} ({line.sku_code})
                </td>
                <td>
                  {line.warehouse_name} ({line.warehouse_code})
                </td>
                <td>{line.shipped_qty}</td>
                <td>{line.previous_shipped_qty}</td>
                <td>{line.new_shipped_qty}</td>
                <td>{line.remaining_qty}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
