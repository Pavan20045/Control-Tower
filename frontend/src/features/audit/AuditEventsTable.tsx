import type { AuditLogItem } from "../../types/api";
import { Fragment } from "react";
import { AuditEventRow } from "./AuditEventRow";
import { AuditEventDetails } from "./AuditEventDetails";
import styles from "../../pages/AuditLogPage.module.css";

interface Props {
  rows: AuditLogItem[];
  expandedId: number | null;
  setExpandedId: (value: number | null) => void;
  showUnchanged: boolean;
  setShowUnchanged: (value: boolean) => void;
}
export function AuditEventsTable({
  rows,
  expandedId,
  setExpandedId,
  showUnchanged,
  setShowUnchanged,
}: Props) {
  return (
    <div className={styles.tableCard}>
      <div className={styles.tableWrap}>
        <table className={styles.table}>
          <thead>
            <tr>
              <th>Date &amp; Time</th>
              <th>Performed By</th>
              <th>Activity</th>
              <th>Affected Entity</th>
              <th>Reason</th>
              <th>Details</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((a) => {
              const isExpanded = expandedId === a.id;
              return (
                <Fragment key={a.id}>
                  <AuditEventRow
                    a={a}
                    isExpanded={isExpanded}
                    onToggle={() => setExpandedId(isExpanded ? null : a.id)}
                  />
                  {isExpanded && (
                    <AuditEventDetails
                      a={a}
                      showUnchanged={showUnchanged}
                      setShowUnchanged={setShowUnchanged}
                    />
                  )}
                </Fragment>
              );
            })}
          </tbody>
        </table>
      </div>
    </div>
  );
}
