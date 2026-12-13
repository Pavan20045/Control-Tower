import { FilterBar } from "../../components/FilterBar";
import { FormField } from "../../components/FormField";
import { Select } from "../../components/Select";
import { SEVERITIES, statusLabel } from "./chartUtils";
import { priorities, type DashboardView } from "./useSupervisorDashboard";
import styles from "./SupervisorDashboard.module.css";

function selectFields(view: DashboardView) {
  const { options, locationId, skuId, severity, priority } = view;
  return [
    {
      key: "location_id",
      label: "Warehouse",
      chosen: locationId,
      all: "All warehouses",
      options: (options?.locations ?? []).map(({ id, name, code }) => ({
        value: String(id),
        label: `${name} (${code})`,
      })),
    },
    {
      key: "sku_id",
      label: "SKU",
      chosen: skuId,
      all: "All SKUs",
      options: (options?.skus ?? []).map(({ id, sku_code, name }) => ({
        value: String(id),
        label: `${sku_code} · ${name}`,
      })),
    },
    {
      key: "severity",
      label: "Exception severity",
      chosen: severity,
      all: "All severities",
      options: SEVERITIES.map((value) => ({ value, label: statusLabel(value) })),
    },
    {
      key: "priority",
      label: "Order priority",
      chosen: priority,
      all: "All priorities",
      options: priorities.map((value) => ({
        value,
        label: value === "MED" ? "Medium" : statusLabel(value),
      })),
    },
  ];
}

export function DashboardFilters({ view }: { view: DashboardView }) {
  const { from, to, riskInput, update, search, setSearch } = view;
  const inputs = [
    { key: "min_risk", label: "Minimum risk", value: riskInput, type: "number", min: 0, max: 100 },
    { key: "date_from", label: "From date (IST)", value: from, type: "date" },
    { key: "date_to", label: "To date (IST)", value: to, type: "date" },
  ];
  return (
    <>
      <FilterBar>
        {selectFields(view).map(({ key, label, chosen, all, options }) => (
          <FormField key={key} id={`supervisor-${key}`} label={label}>
            <Select
              id={`supervisor-${key}`}
              value={String(chosen ?? "")}
              options={[{ value: "", label: all }, ...options]}
              onChange={(value) => update({ [key]: value })}
            />
          </FormField>
        ))}
        {inputs.map(({ key, label, value, type, min, max }) => (
          <FormField key={key} id={`supervisor-${key}`} label={label}>
            <input
              id={`supervisor-${key}`}
              value={value}
              type={type}
              min={min}
              max={max}
              onChange={(event) => update({ [key]: event.target.value })}
            />
          </FormField>
        ))}
        <button
          type="button"
          onClick={() => setSearch({}, { replace: true })}
          disabled={!search.size}
        >
          Clear filters
        </button>
      </FilterBar>
      <p className={styles.muted}>
        Dates use requested shipment (or order creation when absent), exception detection, receipt
        ETA or cancellation, and posted movement dates. Current inventory is a snapshot; order
        filters limit it to matching SKU and warehouse pairs. Delayed and overdue receipt counts can
        overlap.
      </p>
    </>
  );
}
