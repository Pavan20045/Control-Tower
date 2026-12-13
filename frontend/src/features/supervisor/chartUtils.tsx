import { useState } from "react";
import type { Severity } from "../../types/api";
import styles from "./SupervisorDashboard.module.css";
export const SEVERITIES: Severity[] = ["CRITICAL", "HIGH", "MEDIUM", "LOW"];
export const severityValue = (severity: Severity) => "var(--chart-" + severity.toLowerCase() + ")";
export const BASE_COLORS = [
  "var(--chart-stock)",
  "var(--chart-reserved)",
  "var(--chart-free)",
  "var(--chart-high)",
  "var(--chart-low)",
];
export function statusLabel(value: string) {
  const known: Record<string, string> = {
    READY_FULL: "Fully Ready",
    READY_PARTIAL: "Partially Ready",
    WAITING_FOR_STOCK: "Awaiting Supply",
    PARTIALLY_SHIPPED: "Partially Shipped",
    SHIPPED: "Fully Shipped",
    NOT_SHIPPED: "Not Shipped",
  };
  return (
    known[value] ??
    value
      .toLowerCase()
      .replaceAll("_", " ")
      .replace(/(?:^|\s)\S/g, (x) => x.toUpperCase())
  );
}
export function useChartUnit(items: { uom: string }[]) {
  const [choice, setChoice] = useState("");
  const fields = [...new Set(items.map((item) => item.uom))].sort();
  return { fields, selected: fields.includes(choice) ? choice : (fields[0] ?? ""), setChoice };
}
export const none = <p className={styles.muted}>No data for the selected filters.</p>;
