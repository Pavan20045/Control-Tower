import type { Severity } from "../../types/api";
import { formatNumber } from "../../utils/format";
import { SEVERITIES, statusLabel } from "./chartUtils";
import styles from "./SupervisorDashboard.module.css";
export function RiskSummary({ counts }: { counts: Record<Severity, number> }) {
  return (
    <ul className={styles.quantities}>
      {SEVERITIES.map((severity) => (
        <li key={severity}>
          {statusLabel(severity)}: {formatNumber(counts[severity])}
        </li>
      ))}
    </ul>
  );
}
