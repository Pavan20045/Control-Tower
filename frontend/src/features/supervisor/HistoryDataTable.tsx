import type { SupervisorDashboardData } from "./supervisorApi";
import { formatNumber, formatDateOnly } from "../../utils/format";
import { historySeries } from "./historySeries";
import styles from "./SupervisorDashboard.module.css";
export function HistoryDataTable({
  records,
  selected,
}: {
  records: SupervisorDashboardData["charts"]["history"];
  selected: string;
}) {
  return (
    <details>
      <summary>View movement data</summary>
      <div className={styles.dataScroll}>
        <table className={styles.detailTable}>
          <thead>
            <tr>
              <th>Business date (IST)</th>
              {historySeries.map((series) => (
                <th key={series.key}>{series.label}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {records.map((row) => (
              <tr key={row.date}>
                <th scope="row">{formatDateOnly(row.date)}</th>
                {historySeries.map((series) => (
                  <td key={series.key}>
                    {formatNumber(row[series.key])} {selected}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </details>
  );
}
