import { parseApiError } from "../../utils/errors";
import { ReportScopeFields } from "./ReportScopeFields";
import type { LocationOption } from "./supervisorApi";
import type { WarehouseReportState } from "./useWarehouseReport";
import { WarehouseReportActions } from "./WarehouseReportActions";
import { WarehouseReportOutput } from "./WarehouseReportOutput";
import { WarehouseReportSummary } from "./WarehouseReportSummary";
import styles from "./WarehouseIntelligenceReport.module.css";

export function WarehouseReportPanel({
  locations,
  state,
}: {
  locations: LocationOption[];
  state: WarehouseReportState;
}) {
  const { fields, report, result, criteriaChanged, complete, notice } = state;
  return (
    <div id="warehouse-intelligence-panel">
      <ReportScopeFields
        locations={locations}
        {...fields}
        actions={!report && <WarehouseReportActions state={state} />}
      />
      {!complete && <p role="status">Choose a start and end date in chronological order.</p>}
      <WarehouseReportSummary state={state} />
      {criteriaChanged && (
        <p className={styles.notice}>
          The displayed report is from the previous selection. Regenerate to use these filters.
        </p>
      )}
      {result.isError && (
        <p role="alert" className={styles.notice}>
          {parseApiError(result.error).message}
        </p>
      )}
      {report && <WarehouseReportOutput state={state} />}
      {notice && (
        <p role="status" className={styles.notice}>
          {notice}
        </p>
      )}
    </div>
  );
}
