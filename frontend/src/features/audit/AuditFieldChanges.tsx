import type { buildDiffRows } from "./auditPresentation";
import styles from "../../pages/AuditLogPage.module.css";

type DiffRow = ReturnType<typeof buildDiffRows>[number];

function updatedCellClass(changed: boolean, isAdverse: boolean): string {
  if (!changed) return "";
  return isAdverse ? styles.nextCellAdverse : styles.nextCell;
}

export function AuditFieldChanges({ rows, isAdverse }: { rows: DiffRow[]; isAdverse: boolean }) {
  return (
    <table className={styles.diffTable}>
      <thead>
        <tr>
          <th>Field</th>
          <th>Previous Value</th>
          <th>Updated Value</th>
        </tr>
      </thead>
      <tbody>
        {rows.map((d) => (
          <tr key={d.field}>
            <td>{d.field}</td>
            <td className={styles.prevCell}>{d.prev}</td>
            <td className={updatedCellClass(d.changed, isAdverse)}>{d.next}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}
