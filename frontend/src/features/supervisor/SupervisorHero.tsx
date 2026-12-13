import styles from "./SupervisorDashboard.module.css";
import { formatDateTime } from "../../utils/format";
export function SupervisorHero({
  freshness,
  fetching,
  disabled,
  refresh,
}: {
  freshness?: string;
  fetching: boolean;
  disabled: boolean;
  refresh: () => void;
}) {
  return (
    <header className={styles.hero}>
      <div>
        <p className={styles.kicker}>SUPERVISOR</p>
        <h1>Supervisor Dashboard</h1>
        <p>
          Monitor fulfillment risk, physical stock and dispatch progress across distribution
          centers.
        </p>
      </div>
      <div className={styles.refresh}>
        <button type="button" disabled={disabled} onClick={refresh}>
          {fetching ? "Refreshing…" : "Refresh"}
        </button>
        <span>{freshness ? "Last updated: " + formatDateTime(freshness) : "Last updated: —"}</span>
      </div>
    </header>
  );
}
