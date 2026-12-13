import type { AuditLogItem } from "../../types/api";
import { formatDateParts } from "./auditPresentation";
import styles from "../../pages/AuditLogPage.module.css";

interface Props {
  a: AuditLogItem;
  isExpanded: boolean;
  onToggle: () => void;
}
function activityBadgeClass(action: string): string {
  if (action.startsWith("AI_")) return `${styles.badge} ${styles.badgeAi}`;
  if (action.includes("RECEIPT")) return `${styles.badge} ${styles.badgeReceipt}`;
  if (action.includes("INVENTORY")) return `${styles.badge} ${styles.badgeInventory}`;
  return `${styles.badge} ${styles.badgeOrder}`;
}

export function AuditEventRow({ a, isExpanded, onToggle }: Props) {
  const dt = formatDateParts(a.created_at);
  return (
    <tr className={styles.row}>
      <td>
        <div className={styles.dateMain}>{dt.date}</div>
        <div className={styles.timeSub}>{dt.time}</div>
      </td>
      <td>
        <div className={styles.actorCell}>
          <span>{a.actor === "seed" ? "System Seed" : a.actor}</span>
          <span
            className={`${styles.badge} ${
              a.actor === "seed" ? styles.badgeSystem : styles.badgePlanner
            }`}
          >
            {a.actor === "seed" ? "System" : a.role}
          </span>
        </div>
      </td>
      <td>
        <span className={activityBadgeClass(a.action)}>{a.activity_label ?? a.action}</span>
      </td>
      <td>{a.entity_label ?? `${a.entity_type} #${a.entity_id}`}</td>
      <td className={styles.reasonCell}>{a.reason ?? "Not provided"}</td>
      <td>
        <button type="button" className={styles.detailsBtn} onClick={onToggle}>
          {isExpanded ? "Hide Details" : "View Details"}
        </button>
      </td>
    </tr>
  );
}
