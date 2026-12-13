import { Link } from "react-router-dom";
import type { InventoryBalance } from "../../types/api";
import { formatDateTime } from "../../utils/format";
import styles from "./CatalogDetailPanels.module.css";

export function CatalogInventoryPanel({
  rows,
  warehouse,
  labelFor,
}: {
  rows: InventoryBalance[];
  warehouse: boolean;
  labelFor: (id: number) => string;
}) {
  return (
    <div className={warehouse ? styles.panel : `${styles.panel} ${styles.skuPanel}`}>
      {!rows.length ? (
        <p>{warehouse ? "No inventory at this warehouse." : "No inventory for this SKU."}</p>
      ) : (
        <table>
          <thead>
            <tr>
              <th>{warehouse ? "Product" : "Warehouse"}</th>
              <th className={styles.number}>On-hand</th>
              <th>Updated</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((row) => {
              const id = warehouse ? row.sku_id : row.location_id;
              return (
                <tr key={row.id}>
                  <td>
                    <Link to={warehouse ? `/skus/${id}` : `/locations/${id}`}>{labelFor(id)}</Link>
                  </td>
                  <td className={styles.number}>
                    <strong>{row.on_hand_qty}</strong>
                  </td>
                  <td>{formatDateTime(row.updated_at)}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      )}
    </div>
  );
}
