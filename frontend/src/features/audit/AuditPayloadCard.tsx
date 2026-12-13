import styles from "../../pages/AuditLogPage.module.css";

interface Props {
  title: string;
  payload: Record<string, unknown> | null;
  emptyMessage: string;
}
export function AuditPayloadCard({ title, payload, emptyMessage }: Props) {
  return (
    <div className={styles.techCard}>
      <strong>{title}</strong>
      {payload && Object.keys(payload).length > 0 ? (
        <div className={styles.techKvList}>
          {Object.entries(payload).map(([k, v]) => (
            <div key={k} className={styles.techKvRow}>
              <span className={styles.techKvKey}>{k}</span>
              <span className={styles.techKvVal}>
                {v === null || v === undefined
                  ? "null"
                  : typeof v === "object"
                    ? JSON.stringify(v)
                    : String(v)}
              </span>
            </div>
          ))}
        </div>
      ) : (
        <p className={styles.timeSub}>{emptyMessage}</p>
      )}
    </div>
  );
}
