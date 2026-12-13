import { Dialog } from "../../components/Dialog";
import { ViewState } from "../../components/ViewState";
import type { ExceptionSummary, StructuredRecommendation } from "../../types/api";
import styles from "../orders/OrderForms.module.css";
import { ExceptionSummaryContent } from "./ExceptionSummaryContent";

export function ExplainExceptionDialog({
  open,
  summary,
  isLoading,
  error,
  isPlanner = false,
  onSelectAction,
  onRetry,
  onClose,
}: {
  open: boolean;
  summary: ExceptionSummary | null;
  isLoading: boolean;
  error: string | null;
  isPlanner?: boolean;
  onSelectAction?: (rec: StructuredRecommendation) => void;
  onRetry?: () => void;
  onClose: () => void;
}) {
  return (
    <Dialog open={open} title="Exception Summary (Advisory only)" onClose={onClose}>
      {isLoading && <ViewState state={{ status: "loading", label: "Generating summary..." }} />}
      {error && (
        <div>
          <p className={styles.serverError} role="alert">
            {error}
          </p>
          {onRetry && (
            <button type="button" onClick={onRetry} disabled={isLoading}>
              Retry
            </button>
          )}
        </div>
      )}
      {summary && (
        <ExceptionSummaryContent
          summary={summary}
          isPlanner={isPlanner}
          onSelectAction={onSelectAction}
        />
      )}
    </Dialog>
  );
}
