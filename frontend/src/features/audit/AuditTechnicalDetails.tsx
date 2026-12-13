import type { AuditLogItem } from "../../types/api";
import { AuditPayloadCard } from "./AuditPayloadCard";
import styles from "../../pages/AuditLogPage.module.css";

export function AuditTechnicalDetails({ a }: { a: AuditLogItem }) {
  return (
    <details className={styles.techAccordion}>
      <summary className={styles.techSummary}>Technical Details</summary>
      <div className={styles.techGrid}>
        <AuditPayloadCard title="Before" payload={a.before_json} emptyMessage="No prior payload" />
        <AuditPayloadCard title="After" payload={a.after_json} emptyMessage="No updated payload" />
      </div>
    </details>
  );
}
