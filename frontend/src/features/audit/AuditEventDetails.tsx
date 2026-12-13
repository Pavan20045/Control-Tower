import type { AuditLogItem } from "../../types/api";
import { Link } from "react-router-dom";
import { formatDateParts, readShipmentLines } from "./auditPresentation";
import { AuditShipmentTable } from "./AuditShipmentTable";
import { AuditDiffTable } from "./AuditDiffTable";
import { AuditTechnicalDetails } from "./AuditTechnicalDetails";
import styles from "../../pages/AuditLogPage.module.css";

interface Props {
  a: AuditLogItem;
  showUnchanged: boolean;
  setShowUnchanged: (value: boolean) => void;
}
export function AuditEventDetails({ a, showUnchanged, setShowUnchanged }: Props) {
  const dt = formatDateParts(a.created_at);
  const shipmentLines = readShipmentLines(a.after_json);
  return (
    <tr>
      <td colSpan={6} className={styles.expandedCell}>
        <div className={styles.expandedPanel}>
          <div className={styles.overviewGrid}>
            <div>
              <strong>Activity:</strong> {a.activity_label ?? a.action}
            </div>
            <div>
              <strong>Entity:</strong> {a.entity_label ?? `${a.entity_type} #${a.entity_id}`}
            </div>
            <div>
              <strong>Timestamp:</strong> {dt.date}, {dt.time}
            </div>
            <div>
              <strong>Reason:</strong> {a.reason ?? "Not provided"}
            </div>
            <div>
              <strong>Summary:</strong> {a.summary ?? a.activity_label ?? a.action}
            </div>
            {a.related_link && (
              <div>
                <Link to={a.related_link}>
                  View {a.entity_label ?? `${a.entity_type} #${a.entity_id}`} →
                </Link>
              </div>
            )}
          </div>
          {shipmentLines.length > 0 && <AuditShipmentTable shipmentLines={shipmentLines} />}
          <AuditDiffTable
            before={a.before_json}
            after={a.after_json}
            hasShipmentLines={shipmentLines.length > 0}
            isAdverse={a.action.includes("CANCEL")}
            showUnchanged={showUnchanged}
            setShowUnchanged={setShowUnchanged}
          />
          <AuditTechnicalDetails a={a} />
        </div>
      </td>
    </tr>
  );
}
