import styles from "./PurchaseOrderLines.module.css";
import { FormField } from "../../components/FormField";
import { Select } from "../../components/Select";
import type { Location, Sku } from "../../types/api";
import { timeZoneLabel, todayInTimeZone } from "../../utils/format";
import { warehouseZone, type DraftPurchaseOrderLine } from "./purchaseOrderLines";

interface Props {
  line: DraftPurchaseOrderLine;
  number: number;
  skus: Sku[];
  locations: Location[];
  remove?: () => void;
  onChange: (patch: Partial<DraftPurchaseOrderLine>) => void;
}

export function PurchaseOrderLineFields({
  line,
  number,
  skus,
  locations,
  remove,
  onChange,
}: Props) {
  const id = "po-" + line.key;
  const zone = warehouseZone(locations, Number(line.warehouse));
  return (
    <fieldset className={styles.line}>
      <legend>Line {number}</legend>
      <FormField label="SKU" id={id + "-sku"}>
        <Select
          id={id + "-sku"}
          value={line.sku}
          onChange={(sku) => onChange({ sku })}
          options={[
            { value: "", label: "Select SKU" },
            ...skus.map((sku) => ({
              value: String(sku.id),
              label: `${sku.name} (${sku.sku_code})`,
            })),
          ]}
        />
      </FormField>
      <FormField label="Warehouse" id={id + "-warehouse"}>
        <Select
          id={id + "-warehouse"}
          value={line.warehouse}
          onChange={(warehouse) => onChange({ warehouse })}
          options={[
            { value: "", label: "Select warehouse" },
            ...locations.map((location) => ({
              value: String(location.id),
              label: `${location.name} (${location.code})`,
            })),
          ]}
        />
      </FormField>
      <FormField label="Quantity" id={id + "-quantity"}>
        <input
          id={id + "-quantity"}
          inputMode="numeric"
          value={line.quantity}
          onChange={(event) => onChange({ quantity: event.target.value })}
        />
      </FormField>
      <FormField label={`Expected Arrival (12:00 ${timeZoneLabel(zone)})`} id={id + "-arrival"}>
        <input
          id={id + "-arrival"}
          type="date"
          value={line.date || todayInTimeZone(zone)}
          onChange={(event) => onChange({ date: event.target.value })}
        />
      </FormField>
      {remove && (
        <button type="button" onClick={remove}>
          Remove line {number}
        </button>
      )}
    </fieldset>
  );
}
