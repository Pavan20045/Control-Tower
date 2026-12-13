import { parseApiError } from "../../utils/errors";
import { ReportScopeFields } from "./ReportScopeFields";
import { WarehouseReportPreview } from "./WarehouseReportPreview";
import type { LocationOption } from "./supervisorApi";
import styles from "./WarehouseIntelligenceReport.module.css";

import type { WarehouseReportState } from "./useWarehouseReport";
import { WarehouseReportActions } from "./WarehouseReportActions";
import { reportSections } from "./warehouseReportSections";
import { describeReport } from "./warehouseReportMetadata";
export function WarehouseReportPanel({
  locations,
  state,
}: {
  locations: LocationOption[];
  state: WarehouseReportState;
}) {
  const { fields, report, result, criteriaChanged, complete, notice } = state;
  const meta = report ? describeReport(report.data, report.location) : [];
  const sections = report ? reportSections(report.data) : [];
  return (
    <div id="warehouse-intelligence-panel">
      <ReportScopeFields locations={locations} {...fields} />
      {!complete && <p role="status">Choose a start and end date in chronological order.</p>}
      <WarehouseReportActions state={state} meta={meta} sections={sections} />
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
      {notice && (
        <p role="status" className={styles.notice}>
          {notice}
        </p>
      )}
      {report && (
        <WarehouseReportPreview meta={meta} notice={report.data.notice} sections={sections} />
      )}
    </div>
  );
}
