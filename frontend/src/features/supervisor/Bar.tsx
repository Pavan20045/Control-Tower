import styles from "./SupervisorCharts.module.css";
export function Bar({
  value,
  max,
  color,
  label,
  onClick,
}: {
  value: number;
  max: number;
  color: string;
  label: string;
  onClick?: () => void;
}) {
  const width = (value / Math.max(max, 1)) * 100 + "%";
  const style = { width, background: color };
  if (onClick && value > 0) {
    return (
      <button
        type="button"
        className={styles.barSegment}
        style={style}
        title={label}
        aria-label={label}
        onClick={onClick}
      />
    );
  }
  return (
    <span className={styles.barSegment} style={style} title={label} aria-label={label} role="img" />
  );
}
