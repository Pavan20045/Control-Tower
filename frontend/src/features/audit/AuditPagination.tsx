import styles from "../../pages/AuditLogPage.module.css";

interface Props {
  page: number;
  canAdvance: boolean;
  onPageChange: (page: number) => void;
}
export function AuditPagination({ page, canAdvance, onPageChange }: Props) {
  return (
    <div className={styles.pagination}>
      <button type="button" disabled={page <= 1} onClick={() => onPageChange(page - 1)}>
        Previous
      </button>
      <span>Page {page}</span>
      <button type="button" disabled={!canAdvance} onClick={() => onPageChange(page + 1)}>
        Next
      </button>
    </div>
  );
}
