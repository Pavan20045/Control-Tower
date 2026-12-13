import { copyWarehouseReport, printWarehouseReport } from "./reportOutput";
import styles from "./WarehouseIntelligenceReport.module.css";

import type { WarehouseReportState } from "./useWarehouseReport";
import type { ReportSection } from "./warehouseReportSections";
export function WarehouseReportActions({
  state,
  meta,
  sections,
}: {
  state: WarehouseReportState;
  meta: string[];
  sections: ReportSection[];
}) {
  const { result, report, run, complete, setNotice } = state;
  async function copy() {
    if (report) setNotice(await copyWarehouseReport(meta, report.data.notice, sections));
  }
  function download() {
    try {
      setNotice(printWarehouseReport());
    } catch {
      setNotice("Could not open the print dialog. You can copy the report instead.");
    }
  }
  return (
    <div className={styles.actions}>
      <button
        type="button"
        className={styles.primary}
        onClick={() => void run()}
        disabled={!complete || result.isLoading}
      >
        {result.isLoading ? "Generating report…" : report ? "Regenerate report" : "Generate report"}
      </button>
      {report && (
        <>
          <button type="button" onClick={() => void copy()}>
            Copy report
          </button>
          <button type="button" onClick={download}>
            Print / Save as PDF
          </button>
        </>
      )}
    </div>
  );
}
