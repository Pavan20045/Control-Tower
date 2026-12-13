import { Link } from "react-router-dom";
import type { OrderStatus } from "../../types/api";
import styles from "../../pages/DashboardPage.module.css";

const STATUS_COLORS: Record<string, string> = {
  CONFIRMED: "#865D36",
  FULFILLING: "#93785B",
  PARTIALLY_SHIPPED: "#AC8968",
  SHIPPED: "#15803D",
  CANCELED: "#DC2626",
  DRAFT: "#A69080",
};

export function DashboardOrderStatusChart({
  counts,
  totalOrders,
}: {
  counts: Record<OrderStatus, number>;
  totalOrders: number;
}) {
  const radius = 58;
  const circumference = 2 * Math.PI * radius;
  const statusEntries = Object.entries(counts).filter(([, count]) => count > 0);
  let offset = 0;

  return (
    <div className={styles.card}>
      <div className={styles.cardHeader}>
        <h2 className={styles.cardTitle}>Order status</h2>
      </div>
      <div className={styles.donutWrap}>
        <svg
          width="160"
          height="160"
          viewBox="0 0 160 160"
          role="img"
          aria-label="Order status distribution"
        >
          <circle
            cx="80"
            cy="80"
            r={radius}
            fill="none"
            stroke="var(--bg-elevated)"
            strokeWidth="18"
          />
          {statusEntries.map(([st, cnt]) => {
            const seg = totalOrders > 0 ? (cnt / totalOrders) * circumference : 0;
            const dashOffset = -offset;
            offset += seg;
            return (
              <circle
                key={st}
                cx="80"
                cy="80"
                r={radius}
                fill="none"
                stroke={STATUS_COLORS[st] ?? "#3B82F6"}
                strokeWidth="18"
                strokeDasharray={`${seg} ${circumference - seg}`}
                strokeDashoffset={dashOffset}
                transform="rotate(-90 80 80)"
              />
            );
          })}
          <text
            x="80"
            y="76"
            textAnchor="middle"
            fill="var(--text-primary)"
            fontSize="24"
            fontWeight="700"
          >
            {totalOrders}
          </text>
          <text x="80" y="96" textAnchor="middle" fill="var(--text-secondary)" fontSize="11">
            Total orders
          </text>
        </svg>
        <div className={styles.legendList}>
          {statusEntries.map(([st, cnt]) => (
            <Link key={st} to={`/orders?status=${st}`} className={styles.legendItem}>
              <span className={styles.legendLeft}>
                <span
                  className={styles.dot}
                  style={{ background: STATUS_COLORS[st] ?? "#3B82F6" }}
                />
                <span>{st.replace(/_/g, " ")}</span>
              </span>
              <strong>{cnt}</strong>
            </Link>
          ))}
        </div>
      </div>
    </div>
  );
}
