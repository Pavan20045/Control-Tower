import type { ReactNode } from "react";
import styles from "./FilterBar.module.css";

type Props = {
  children: ReactNode;
  label?: string;
  compact?: boolean;
  onClear?: () => void;
  clearDisabled?: boolean;
};

export function FilterBar({
  children,
  label = "Filters",
  compact = false,
  onClear,
  clearDisabled,
}: Props) {
  return (
    <section
      className={compact ? `${styles.bar} ${styles.compact}` : styles.bar}
      aria-label={label}
    >
      {children}
      {onClear && (
        <button type="button" className={styles.clear} disabled={clearDisabled} onClick={onClear}>
          Clear Filters
        </button>
      )}
    </section>
  );
}
