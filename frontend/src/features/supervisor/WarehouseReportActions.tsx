import { copyWarehouseReport } from "./reportOutput";
import type { WarehouseReportState } from "./useWarehouseReport";
import type { ReportSection } from "./warehouseReportSections";
import styles from "./WarehouseIntelligenceReport.module.css";

type ReportOutput = {
  meta: string[];
  sections: ReportSection[];
  view: () => void;
  download: () => void;
};

export function WarehouseReportActions({
  state,
  output,
}: {
  state: WarehouseReportState;
  output?: ReportOutput;
}) {
  const { result, report, run, complete, setNotice } = state;
  async function copy() {
    if (!report || !output) return;
    setNotice(await copyWarehouseReport(output.meta, report.data.notice, output.sections));
  }
  return (
    <div className={styles.actions}>
      {output && (
        <>
          <button type="button" className={styles.primary} onClick={output.view}>
            View Full Report
          </button>
          <button
            type="button"
            onClick={output.download}
            title="Choose Save as PDF in the print dialog"
          >
            Download PDF
          </button>
          <button type="button" onClick={() => void copy()}>
            Copy Report
          </button>
        </>
      )}
      <button
        type="button"
        className={output ? undefined : styles.primary}
        onClick={() => void run()}
        disabled={!complete || result.isLoading}
      >
        {result.isLoading
          ? report
            ? "Regenerating report…"
            : "Generating report…"
          : report
            ? "Regenerate Report"
            : "Generate report"}
      </button>
    </div>
  );
}
