import type { ReactNode } from "react";
import styles from "./SupervisorDashboard.module.css";
export function ChartPanel({
  title,
  note,
  children,
}: {
  title: string;
  note?: string;
  children: ReactNode;
}) {
  return (
    <section className={styles.panel} aria-label={title}>
      <h3>{title}</h3>
      {note && <p className={styles.muted}>{note}</p>}
      {children}
    </section>
  );
}
