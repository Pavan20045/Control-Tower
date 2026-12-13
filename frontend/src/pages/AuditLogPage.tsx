import { SignInNotice } from "../features/auth/ReviewerAccess";
import { useState } from "react";
import { ViewState } from "../components/ViewState";
import { parseApiError } from "../utils/errors";
import styles from "./AuditLogPage.module.css";
import { AuditFilters } from "../features/audit/AuditFilters";
import { AuditEventsTable } from "../features/audit/AuditEventsTable";
import type { ReactNode } from "react";
import { useAuditLog, AUDIT_PAGE_SIZE } from "../features/audit/useAuditLog";
import { AuditPagination } from "../features/audit/AuditPagination";

function getAuditViewState(
  auditQuery: ReturnType<typeof useAuditLog>["auditQuery"],
  rowCount: number,
  children: ReactNode,
) {
  return auditQuery.isLoading
    ? ({ status: "loading" } as const)
    : auditQuery.isError
      ? ({
          status: "error",
          message: parseApiError(auditQuery.error).message,
          onRetry: auditQuery.refetch,
        } as const)
      : rowCount === 0
        ? ({ status: "empty", title: "No audit logs found." } as const)
        : ({
            status: "ready",
            children,
          } as const);
}

export function AuditLogPage() {
  const log = useAuditLog();
  const { isGuest, entityType, action, actor, role, sort, page, auditQuery, updateParam } = log;
  const [expandedId, setExpandedId] = useState<number | null>(null);
  const [showUnchanged, setShowUnchanged] = useState(false);
  const rows = auditQuery.data ?? [];
  return (
    <section className={styles.page}>
      <header className={styles.header}>
        <h1 className={styles.title}>Audit Log</h1>
        <p className={styles.subtitle}>
          Track operational changes, planner actions and AI-approved updates.
        </p>
      </header>
      <AuditFilters
        entityType={entityType}
        action={action}
        actor={actor}
        role={role}
        sort={sort}
        updateParam={updateParam}
        clearFilters={log.clearFilters}
      />
      {isGuest ? (
        <SignInNotice>Sign in to view the audit trail and change details.</SignInNotice>
      ) : (
        <ViewState
          state={getAuditViewState(
            auditQuery,
            rows.length,
            <AuditEventsTable
              rows={rows}
              expandedId={expandedId}
              setExpandedId={setExpandedId}
              showUnchanged={showUnchanged}
              setShowUnchanged={setShowUnchanged}
            />,
          )}
        />
      )}
      <AuditPagination
        page={page}
        canAdvance={rows.length >= AUDIT_PAGE_SIZE}
        onPageChange={(next) => updateParam("page", String(next))}
      />
    </section>
  );
}
