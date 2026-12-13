import { Link } from "react-router-dom";
import type { OrderListItem } from "../../types/api";
import { formatDateOnly } from "../../utils/format";
import { orderDetailPath } from "../orders/orderPaths";
import styles from "../../pages/DashboardPage.module.css";

export function DashboardAttentionOrders({ orders }: { orders: OrderListItem[] }) {
  const attentionOrders = orders.filter((order) => order.risk_score > 0);
  return (
    <div className={styles.card}>
      <div className={styles.cardHeader}>
        <h2 className={styles.cardTitle}>Orders requiring attention</h2>
        <Link to="/orders?sort=risk">View all</Link>
      </div>
      {attentionOrders.length === 0 ? (
        <p style={{ margin: 0, color: "var(--text-secondary)" }}>No orders at risk.</p>
      ) : (
        <div className={styles.tableWrap}>
          <table className={styles.table}>
            <thead>
              <tr>
                <th>Order</th>
                <th>Customer</th>
                <th>Priority</th>
                <th>Requested</th>
                <th>Promised</th>
                <th>Risk</th>
              </tr>
            </thead>
            <tbody>
              {attentionOrders.map((o) => (
                <tr key={o.id}>
                  <td>
                    <Link to={orderDetailPath(o.order_number)}>{o.order_number}</Link>
                  </td>
                  <td>{o.customer_name}</td>
                  <td>{o.priority}</td>
                  <td>{formatDateOnly(o.requested_ship_date)}</td>
                  <td>{formatDateOnly(o.promised_date)}</td>
                  <td>{o.risk_score}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
