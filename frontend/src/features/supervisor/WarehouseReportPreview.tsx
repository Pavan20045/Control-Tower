import styles from "./WarehouseIntelligenceReport.module.css";

import { WarehouseReportEntry } from "./WarehouseReportEntry";
import { REPORT_TITLE, type ReportSection } from "./warehouseReportSections";
export function WarehouseReportPreview({
  meta,
  notice,
  sections,
}: {
  meta: string[];
  notice: string | null;
  sections: ReportSection[];
}) {
  return (
    <article
      data-print-warehouse-report
      aria-label="Generated warehouse intelligence report"
      className={styles.report}
    >
      <h2 className={styles.printOnlyHeading}>{REPORT_TITLE}</h2>
      <p className={styles.printOnlyHeading}>Advisory only. No operational actions were applied.</p>
      <dl className={styles.metadata}>
        {meta.map((item) => {
          const split = item.indexOf(": ");
          return (
            <div key={item}>
              <dt>{item.slice(0, split)}</dt>
              <dd>{item.slice(split + 2)}</dd>
            </div>
          );
        })}
      </dl>
      {notice && <p className={styles.notice}>{notice}</p>}
      {sections.map(({ title, entries }, index) => (
        <section key={title} className={styles.section}>
          <h3>
            <span>{String(index + 1).padStart(2, "0")}</span> {title}
          </h3>
          {entries.map((entry, entryIndex) => (
            <WarehouseReportEntry key={entryIndex} entry={entry} />
          ))}
        </section>
      ))}
    </article>
  );
}
