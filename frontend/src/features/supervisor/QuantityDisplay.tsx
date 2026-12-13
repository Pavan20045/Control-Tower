import { formatNumber } from "../../utils/format";
import type { Quantity } from "./supervisorApi";
import styles from "./SupervisorDashboard.module.css";
export function QuantityDisplay({ items }: { items: Quantity[] }) {
  return items.length === 0 ? (
    <span>None</span>
  ) : (
    <ul className={styles.quantities}>
      {items.map(({ qty, uom }) => (
        <li key={uom}>
          {formatNumber(qty)} {uom}
        </li>
      ))}
    </ul>
  );
}
