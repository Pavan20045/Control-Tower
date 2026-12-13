import styles from "./CatalogDetailPanels.module.css";

interface Metric {
  label: string;
  value: number | string;
  attention?: boolean;
}

export function CatalogDetailMetrics({
  items,
  warehouse,
}: {
  items: Metric[];
  warehouse?: boolean;
}) {
  return (
    <div className={warehouse ? `${styles.metrics} ${styles.metricsWarehouse}` : styles.metrics}>
      {items.map(({ label, value, attention }) => (
        <div className={styles.metric} key={label}>
          <strong className={attention ? styles.attention : undefined}>{value}</strong>
          <div>{label}</div>
        </div>
      ))}
    </div>
  );
}
