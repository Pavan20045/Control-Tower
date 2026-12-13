import type { HistoryProvenance } from "./forecastApi";
import styles from "./Forecasting.module.css";

const historyLabels = {
  synthetic_demo: {
    title: "Synthetic demo history",
    note: "These results use generated demo orders, not actual customer demand.",
  },
  mixed: {
    title: "Mixed operational and synthetic demo history",
    note: "These results include generated demo orders alongside other recorded orders.",
  },
};

export function getDemoProvenance(provenance: HistoryProvenance | undefined) {
  if (provenance !== "synthetic_demo" && provenance !== "mixed") return null;
  return historyLabels[provenance];
}

export function ForecastProvenance({ provenance }: { provenance: HistoryProvenance | undefined }) {
  const history = getDemoProvenance(provenance);
  if (!history) return null;
  return (
    <aside className={styles.provenance} aria-label="Forecast history provenance">
      <strong>{history.title}</strong>
      <p>{history.note} Do not use them as evidence of real-world forecast accuracy.</p>
    </aside>
  );
}
