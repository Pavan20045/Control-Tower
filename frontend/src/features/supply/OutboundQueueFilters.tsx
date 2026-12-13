import { FilterBar } from "../../components/FilterBar";
import { FormField } from "../../components/FormField";
import { Select } from "../../components/Select";
import type { Priority } from "../../types/api";
import { useGetLocationsQuery, useGetSkusQuery } from "../catalog/catalogApi";
import type { DispatchReadiness, ShipmentProgress } from "./outboundApi";
import { READINESS, PROGRESS, filterOptions } from "./outboundLabels";
import type { OutboundFilterState } from "./useOutboundQueue";

export function OutboundQueueFilters({
  value,
  onChange,
  onClear,
}: {
  value: OutboundFilterState;
  onClear: () => void;
  onChange: <Key extends keyof OutboundFilterState>(
    key: Key,
    value: OutboundFilterState[Key],
  ) => void;
}) {
  const { search, sku, warehouse, priority, readiness, progress } = value;
  const { data: skus = [] } = useGetSkusQuery();
  const { data: locations = [] } = useGetLocationsQuery();
  return (
    <FilterBar
      compact
      label="Outbound order filters"
      onClear={onClear}
      clearDisabled={!Object.values(value).some(Boolean)}
    >
      <FormField id="outbound-search" label="Search">
        <input
          id="outbound-search"
          aria-label="Search orders, customers or SKUs"
          type="search"
          maxLength={128}
          placeholder="Order, customer or SKU"
          value={search}
          onChange={(e) => onChange("search", e.target.value)}
        />
      </FormField>
      <FormField id="outbound-sku" label="SKU">
        <Select
          id="outbound-sku"
          value={sku}
          onChange={(v) => onChange("sku", v)}
          options={[
            { value: "", label: "All SKUs" },
            ...skus.map((s) => ({ value: String(s.id), label: s.sku_code + " · " + s.name })),
          ]}
        />
      </FormField>
      <FormField id="outbound-warehouse" label="Warehouse">
        <Select
          id="outbound-warehouse"
          value={warehouse}
          onChange={(v) => onChange("warehouse", v)}
          options={[
            { value: "", label: "All warehouses" },
            ...locations.map((l) => ({
              value: String(l.id),
              label: l.name + " (" + l.code + ")",
            })),
          ]}
        />
      </FormField>
      <FormField id="outbound-priority" label="Priority">
        <Select
          id="outbound-priority"
          value={priority}
          onChange={(v) => onChange("priority", v as Priority | "")}
          options={filterOptions("All priorities", { HIGH: "High", MED: "Medium", LOW: "Low" })}
        />
      </FormField>
      <FormField id="outbound-readiness" label="Dispatch readiness">
        <Select
          id="outbound-readiness"
          value={readiness}
          onChange={(v) => onChange("readiness", v as DispatchReadiness | "")}
          options={filterOptions("All readiness levels", READINESS)}
        />
      </FormField>
      <FormField id="outbound-progress" label="Shipment status">
        <Select
          id="outbound-progress"
          value={progress}
          onChange={(v) => onChange("progress", v as ShipmentProgress | "")}
          options={filterOptions("All shipment statuses", PROGRESS)}
        />
      </FormField>
    </FilterBar>
  );
}
