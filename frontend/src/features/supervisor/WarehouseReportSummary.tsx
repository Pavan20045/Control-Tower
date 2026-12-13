import { formatDateTime, formatNumber } from "../../utils/format";
import type { WarehouseReportState } from "./useWarehouseReport";
import styles from "./WarehouseIntelligenceReport.module.css";

const summaryLimit = 360;

function briefSummary(value: string) {
  const text = value.trim();
  if (text.length <= summaryLimit) return text;
  const wordEnd = text.lastIndexOf(" ", summaryLimit);
  return text.slice(0, wordEnd >= summaryLimit * 0.75 ? wordEnd : summaryLimit) + "…";
}

function generationStatus({ report, result }: WarehouseReportState): string {
  if (result.isLoading) return report ? "Regenerating; previous report retained." : "Generating…";
  if (result.isError)
    return report ? "Regeneration failed; previous report retained." : "Generation failed.";
  return report ? "Generated successfully" : "Not generated";
}

export function WarehouseReportSummary({ state }: { state: WarehouseReportState }) {
  const { report } = state;
  const kpis = report?.data.snapshot.kpis;
  return (
    <section className={styles.summary} aria-label="Report summary">
      <div className={styles.summaryStatus}>
        <p role="status">
          <strong>Report status:</strong> {generationStatus(state)}
        </p>
        {report && (
          <p>
            <strong>Generated at:</strong>{" "}
            <time dateTime={report.data.generated_at}>
              {formatDateTime(report.data.generated_at)}
            </time>
          </p>
        )}
      </div>
      {report && kpis && (
        <>
          <h3>Executive Summary</h3>
          <p>{briefSummary(report.data.executive_summary)}</p>
          <h3>Key findings</h3>
          <ul className={styles.findings}>
            <li>
              <strong>{formatNumber(kpis.affected_orders)}</strong> affected orders
            </li>
            <li>
              <strong>
                {formatNumber(kpis.critical_exceptions)} / {formatNumber(kpis.high_exceptions)}
              </strong>{" "}
              critical / high exceptions
            </li>
            <li>
              <strong>{formatNumber(kpis.ready_orders)}</strong> orders ready for dispatch
            </li>
          </ul>
          {report.data.notice && <p className={styles.notice}>{report.data.notice}</p>}
        </>
      )}
    </section>
  );
}
