import { Link } from "react-router-dom";
import type { Receipt } from "../../types/api";
import { formatDateTime } from "../../utils/format";
import styles from "./CatalogDetailPanels.module.css";

export function CatalogReceiptsPanel({
  rows,
  warehouse,
  labelFor,
}: {
  rows: Receipt[];
  warehouse: boolean;
  labelFor: (id: number) => string;
}) {
  return (
    <div className={warehouse ? styles.panel : `${styles.panel} ${styles.skuPanel}`}>
      {!rows.length ? (
        <p>{warehouse ? "No receipts for this warehouse." : "No receipts for this SKU."}</p>
      ) : (
        <table>
          <thead>
            <tr>
              <th>Receipt</th>
              <th>{warehouse ? "Product" : "Warehouse"}</th>
              <th className={styles.number}>Qty</th>
              <th>ETA</th>
              <th>Status</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((row) => (
              <tr key={row.id}>
                <td>
                  <Link to={`/supply?tab=receipts&receipt=${encodeURIComponent(row.receipt_code)}`}>
                    {row.receipt_code}
                  </Link>
                </td>
                <td>{labelFor(warehouse ? row.sku_id : row.location_id)}</td>
                <td className={styles.number}>{row.quantity}</td>
                <td>{formatDateTime(row.expected_arrival_time)}</td>
                <td>{row.status}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  );
}
