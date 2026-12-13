import { FilterBar } from "../../components/FilterBar";
import { FormField } from "../../components/FormField";
import type { Location, ReceiptStatus, Sku } from "../../types/api";

type Props = {
  hasReceiptLink: boolean;
  skuFilter: string;
  locFilter: string;
  statusFilter: ReceiptStatus | "";
  skus: Sku[];
  locations: Location[];
  setSkuFilter: (value: string) => void;
  setLocFilter: (value: string) => void;
  setStatusFilter: (value: ReceiptStatus | "") => void;
  onCreate?: () => void;
};

export function ReceiptFilters({
  hasReceiptLink,
  skuFilter,
  locFilter,
  statusFilter,
  skus,
  locations,
  setSkuFilter,
  setLocFilter,
  setStatusFilter,
  onCreate,
}: Props) {
  return (
    <FilterBar>
      <FormField id="rec-sku" label="SKU">
        <select
          id="rec-sku"
          disabled={hasReceiptLink}
          value={skuFilter}
          onChange={(e) => setSkuFilter(e.target.value)}
        >
          <option value="">All SKUs</option>
          {skus.map((s) => (
            <option key={s.id} value={s.id}>
              {s.sku_code}
            </option>
          ))}
        </select>
      </FormField>
      <FormField id="rec-loc" label="Location">
        <select
          id="rec-loc"
          disabled={hasReceiptLink}
          value={locFilter}
          onChange={(e) => setLocFilter(e.target.value)}
        >
          <option value="">All Locations</option>
          {locations.map((l) => (
            <option key={l.id} value={l.id}>
              {l.code}
            </option>
          ))}
        </select>
      </FormField>
      <FormField id="rec-status" label="Status">
        <select
          id="rec-status"
          disabled={hasReceiptLink}
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value as ReceiptStatus | "")}
        >
          <option value="">All</option>
          <option value="PLANNED">PLANNED</option>
          <option value="IN_TRANSIT">IN_TRANSIT</option>
          <option value="RECEIVED">RECEIVED</option>
          <option value="CANCELED">CANCELED</option>
        </select>
      </FormField>
      {onCreate && (
        <button type="button" onClick={onCreate}>
          + New Receipt
        </button>
      )}
    </FilterBar>
  );
}
