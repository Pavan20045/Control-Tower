import { useEffect, useMemo, useState } from "react";
import { flushSync } from "react-dom";
import { Dialog } from "../../components/Dialog";
import { printWarehouseReport } from "./reportOutput";
import type { WarehouseReportState } from "./useWarehouseReport";
import { WarehouseReportActions } from "./WarehouseReportActions";
import { describeReport } from "./warehouseReportMetadata";
import { WarehouseReportPreview } from "./WarehouseReportPreview";
import { REPORT_TITLE, reportSections } from "./warehouseReportSections";
import styles from "./WarehouseIntelligenceReport.module.css";

function useReportPrint(setNotice: (message: string) => void) {
  const [printing, setPrinting] = useState(false);

  useEffect(() => {
    if (!printing) return;
    const clear = () => setPrinting(false);
    window.addEventListener("afterprint", clear);
    return () => window.removeEventListener("afterprint", clear);
  }, [printing]);

  function download() {
    if (typeof window.print !== "function") {
      setNotice("Printing is unavailable in this browser.");
      return;
    }
    // Mount the full saved report for print without opening the on-screen dialog.
    flushSync(() => setPrinting(true));
    try {
      setNotice(printWarehouseReport());
    } catch {
      setPrinting(false);
      setNotice("Could not open the print dialog. You can copy the report instead.");
    }
  }

  return { printing, download, clearPrint: () => setPrinting(false) };
}

function describeOutput(report: WarehouseReportState["report"]) {
  if (!report) return null;
  return {
    meta: describeReport(report.data, report.location),
    sections: reportSections(report.data),
    notice: report.data.notice,
  };
}

export function WarehouseReportOutput({ state }: { state: WarehouseReportState }) {
  const [viewing, setViewing] = useState(false);
  const { report, setNotice } = state;
  const { printing, download, clearPrint } = useReportPrint(setNotice);
  const output = useMemo(() => describeOutput(report), [report]);

  function view() {
    clearPrint();
    setViewing(true);
  }

  if (!output) return null;
  const preview = <WarehouseReportPreview {...output} />;
  return (
    <>
      <WarehouseReportActions state={state} output={{ ...output, view, download }} />
      {viewing && (
        <div className={styles.reportDialog}>
          <Dialog open title={REPORT_TITLE} onClose={() => setViewing(false)}>
            {preview}
          </Dialog>
        </div>
      )}
      {printing && !viewing && (
        <div className={styles.printContainer} aria-hidden="true">
          {preview}
        </div>
      )}
    </>
  );
}
