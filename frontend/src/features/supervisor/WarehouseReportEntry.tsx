import { Link } from "react-router-dom";
import styles from "./WarehouseIntelligenceReport.module.css";
import type { ReportEntry } from "./warehouseReportSections";
export function WarehouseReportEntry({ entry }: { entry: ReportEntry }) {
  return (
    <div className={styles.entry}>
      {entry.title && <h4>{entry.title}</h4>}
      {entry.lines.map((line, lineIndex) => (
        <p key={lineIndex}>{line}</p>
      ))}
      {entry.links && (
        <div className={styles.links}>
          {entry.links.map(({ label, path }) => (
            <Link key={path + label} to={path}>
              {label}
            </Link>
          ))}
        </div>
      )}
    </div>
  );
}
