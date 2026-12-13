import { Link } from "react-router-dom";
import type { ExceptionType } from "../../types/api";
import styles from "../../pages/DashboardPage.module.css";

const EXC_COLORS: Record<string, string> = {
  BACKORDER: "#DC2626",
  LATE_PROMISE: "#B45309",
  CANCELED_RECEIPT: "#865D36",
  HIGH_PRIORITY_SHORTAGE: "#93785B",
  DELAYED_RECEIPT: "#AC8968",
};

export function DashboardExceptionChart({
  counts,
  openCount,
}: {
  counts: Record<ExceptionType, number>;
  openCount: number;
}) {
  const entries = Object.entries(counts).filter(([, count]) => count > 0);
  const maxExc = Math.max(1, ...Object.values(counts));
  return (
    <div className={styles.card}>
      <div className={styles.cardHeader}>
        <h2 className={styles.cardTitle}>Exception distribution</h2>
        <span style={{ color: "var(--color-warning)", fontWeight: 600 }}>{openCount} Open</span>
      </div>
      <div className={styles.barList}>
        {entries.map(([tp, cnt]) => (
          <Link key={tp} to={`/exceptions?type=${tp}`} className={styles.barRow}>
            <div className={styles.barMeta}>
              <span>{tp.replace(/_/g, " ")}</span>
              <strong>{cnt}</strong>
            </div>
            <div className={styles.barTrack}>
              <div
                className={styles.barFill}
                style={{
                  width: `${Math.round((cnt / maxExc) * 100)}%`,
                  background: EXC_COLORS[tp] ?? "#3B82F6",
                }}
              />
            </div>
          </Link>
        ))}
      </div>
    </div>
  );
}
