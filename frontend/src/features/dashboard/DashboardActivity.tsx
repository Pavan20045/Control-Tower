import { Link } from "react-router-dom";
import { SignInNotice } from "../auth/ReviewerAccess";
import type { AuditLogItem, Receipt } from "../../types/api";
import { dateOfInstant, formatDateOnly } from "../../utils/format";
import styles from "../../pages/DashboardPage.module.css";

export function DashboardActivity({
  activeReceipts,
  recentLogs,
  isGuest,
}: {
  activeReceipts: Receipt[];
  recentLogs: AuditLogItem[];
  isGuest: boolean;
}) {
  return (
    <div className={styles.chartsGrid}>
      <div className={styles.card}>
        <div className={styles.cardHeader}>
          <h2 className={styles.cardTitle}>Upcoming &amp; Overdue Receipts</h2>
          <Link to="/supply?tab=receipts">View all</Link>
        </div>
        {activeReceipts.length === 0 ? (
          <p style={{ margin: 0, color: "var(--text-secondary)" }}>No active inbound receipts.</p>
        ) : (
          <div className={styles.legendList}>
            {activeReceipts.slice(0, 5).map((r) => (
              <Link
                key={r.id}
                to={"/supply?" + new URLSearchParams({ tab: "receipts", receipt: r.receipt_code })}
                className={styles.legendItem}
              >
                <span>
                  {r.receipt_code} — {r.status}
                </span>
                <span>{formatDateOnly(dateOfInstant(r.expected_arrival_time))}</span>
              </Link>
            ))}
          </div>
        )}
      </div>

      <div className={styles.card}>
        <div className={styles.cardHeader}>
          <h2 className={styles.cardTitle}>Recent Activities</h2>
          <Link to="/audit">View all</Link>
        </div>
        {isGuest ? (
          <SignInNotice>Sign in to view recent operational and AI activity.</SignInNotice>
        ) : (
          <div className={styles.legendList}>
            {recentLogs.map((a) => (
              <Link key={a.id} to="/audit" className={styles.legendItem}>
                <span>{a.activity_label ?? a.action}</span>
                <span>{a.entity_label ?? a.entity_type + " #" + a.entity_id}</span>
              </Link>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
