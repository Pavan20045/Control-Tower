import { FilterBar } from "../../components/FilterBar";
import { Select } from "../../components/Select";
import type { Location, Sku } from "../../types/api";
import { FORECAST_HORIZONS, type ForecastHorizon } from "./forecastApi";
import styles from "./Forecasting.module.css";

export interface ForecastSelection {
  sku: string;
  warehouse: string;
  horizon: ForecastHorizon;
}

interface Props {
  selection: ForecastSelection;
  onChange: (selection: ForecastSelection) => void;
  warehouses: Location[];
  skus: Sku[];
  canGenerate: boolean;
  canRefresh: boolean;
  fetching: boolean;
  onGenerate: () => void;
  onRefresh: () => void;
}

const horizonOptions = FORECAST_HORIZONS.map((n) => ({ value: String(n), label: `${n} days` }));

export function ForecastControls(props: Props) {
  const { selection, onChange, warehouses, skus } = props;
  const skuOptions = [
    { value: "", label: "Select SKU", disabled: true },
    ...skus.map(({ id, sku_code, name }) => ({
      value: String(id),
      label: `${sku_code} · ${name}`,
    })),
  ];
  const warehouseOptions = [
    { value: "", label: "Select warehouse", disabled: true },
    ...warehouses.map(({ id, code, name }) => ({ value: String(id), label: `${code} · ${name}` })),
  ];
  return (
    <FilterBar label="Forecast scope">
      <div className={styles.field}>
        <label htmlFor="forecast-sku">SKU</label>
        <Select
          id="forecast-sku"
          aria-label="SKU"
          options={skuOptions}
          searchable
          value={selection.sku}
          onChange={(sku) => onChange({ ...selection, sku })}
        />
      </div>
      <div className={styles.field}>
        <label htmlFor="forecast-warehouse">Warehouse</label>
        <Select
          id="forecast-warehouse"
          aria-label="Warehouse"
          options={warehouseOptions}
          value={selection.warehouse}
          onChange={(warehouse) => onChange({ ...selection, warehouse })}
        />
      </div>
      <div className={styles.horizonField}>
        <label htmlFor="forecast-horizon">Forecast horizon</label>
        <Select
          id="forecast-horizon"
          aria-label="Forecast horizon"
          options={horizonOptions}
          value={String(selection.horizon)}
          onChange={(value) => {
            const horizon = FORECAST_HORIZONS.find((n) => String(n) === value);
            if (horizon) onChange({ ...selection, horizon });
          }}
        />
      </div>
      <div className={styles.actions}>
        <button
          type="button"
          className={styles.primary}
          onClick={props.onGenerate}
          disabled={!props.canGenerate || props.fetching}
        >
          Generate Forecast
        </button>
        <button
          type="button"
          onClick={props.onRefresh}
          disabled={!props.canRefresh || props.fetching}
        >
          Refresh
        </button>
      </div>
    </FilterBar>
  );
}
