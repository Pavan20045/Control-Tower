import type { ReactNode } from "react";
import styles from "./FilterBar.module.css";

export function FilterBar({ children }: { children: ReactNode }) {
  return (
    <section className={styles.bar} aria-label="Filters">
      {children}
    </section>
  );
}
