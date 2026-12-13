import styles from "./SupervisorCharts.module.css";
export function UnitPicker({
  fields,
  value,
  onChange,
  label,
}: {
  fields: string[];
  value: string;
  onChange: (unit: string) => void;
  label: string;
}) {
  if (fields.length < 2) return null;
  return (
    <label className={styles.chartFilter}>
      {label}
      <select value={value} onChange={(e) => onChange(e.target.value)}>
        {fields.map((uom) => (
          <option key={uom}>{uom}</option>
        ))}
      </select>
    </label>
  );
}
