import { formatNumber } from "../../utils/format";
import { DataTable } from "../../components/DataTable";
import type { SupervisorDashboardData } from "./supervisorApi";
import styles from "./SupervisorDashboard.module.css";
import { issueColumns } from "./supervisorIssueColumns";
export function IssueList({
  issues,
  onPage,
}: {
  issues: SupervisorDashboardData["issues"];
  onPage: (page: number) => void;
}) {
  const pages = Math.max(1, Math.ceil(issues.total / issues.page_size));
  return (
    <section className={styles.panel} aria-labelledby="supervisor-issues-heading">
      <div className={styles.sectionHeading}>
        <div>
          <h2 id="supervisor-issues-heading">Critical Issues: Immediate Attention</h2>
          <p>
            All unresolved exceptions, highest risk first. Lower-severity issues remain in the list.
          </p>
        </div>
        <strong>{formatNumber(issues.total)} unresolved</strong>
      </div>
      {issues.items.length ? (
        <DataTable
          caption="Unresolved exceptions by descending risk"
          rows={issues.items}
          columns={issueColumns}
          getRowKey={(issue) => issue.id}
        />
      ) : (
        <p className={styles.muted}>No unresolved exceptions on this page or for these filters.</p>
      )}
      {issues.total > issues.page_size || issues.page > 1 ? (
        <nav className={styles.pager} aria-label="Issue pages">
          <button type="button" disabled={issues.page <= 1} onClick={() => onPage(issues.page - 1)}>
            Previous
          </button>
          <span>
            Page {issues.page} of {pages}
          </span>
          <button
            type="button"
            disabled={issues.page >= pages}
            onClick={() => onPage(issues.page + 1)}
          >
            Next
          </button>
        </nav>
      ) : null}
    </section>
  );
}
