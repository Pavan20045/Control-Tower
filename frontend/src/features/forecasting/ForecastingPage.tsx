import { skipToken } from "@reduxjs/toolkit/query";
import { useState } from "react";
import { useGetLocationsQuery, useGetSkusQuery } from "../catalog/catalogApi";
import { parseApiError } from "../../utils/errors";
import { ForecastControls, type ForecastSelection } from "./ForecastControls";
import { type ForecastScope, useGetDemandForecastQuery } from "./forecastApi";
import { ForecastResults } from "./ForecastResults";
import styles from "./Forecasting.module.css";

const initialSelection: ForecastSelection = { sku: "", warehouse: "", horizon: 14 };

function matches(scope: ForecastScope | null, selection: ForecastSelection) {
  return (
    scope !== null &&
    String(scope.sku_id) === selection.sku &&
    String(scope.location_id) === selection.warehouse &&
    scope.horizon_days === selection.horizon
  );
}

export function ForecastingPage() {
  const [selection, setSelection] = useState<ForecastSelection>(initialSelection);
  const [generated, setGenerated] = useState<ForecastScope | null>(null);
  const skus = useGetSkusQuery();
  const warehouses = useGetLocationsQuery();
  const sku = skus.data?.find((row) => String(row.id) === selection.sku);
  const warehouse = warehouses.data?.find((row) => String(row.id) === selection.warehouse);
  const activeScope = matches(generated, selection) && sku && warehouse ? generated : null;
  const request = useGetDemandForecastQuery(activeScope ?? skipToken, {
    refetchOnMountOrArgChange: true,
  });
  const catalogError = skus.isError || warehouses.isError;
  const catalogLoading = skus.isLoading || warehouses.isLoading;
  const selectable = !catalogError && sku !== undefined && warehouse !== undefined;

  function refresh() {
    if (activeScope) void request.refetch();
  }

  function generate() {
    if (!selectable) return;
    if (activeScope) {
      refresh();
      return;
    }
    setGenerated({ sku_id: sku.id, location_id: warehouse.id, horizon_days: selection.horizon });
  }

  function changeScope(next: ForecastSelection) {
    setSelection(next);
    if (!matches(generated, next)) setGenerated(null);
  }

  return (
    <div className={styles.page}>
      <header className={styles.heading}>
        <h1>Forecasting</h1>
        <p>
          Estimate future demand from historical orders for one SKU and warehouse. Forecasts are
          advisory and do not change allocation, ATP, or inventory.
        </p>
      </header>
      <ForecastControls
        selection={selection}
        onChange={changeScope}
        skus={skus.data ?? []}
        warehouses={warehouses.data ?? []}
        canGenerate={selectable}
        canRefresh={Boolean(activeScope)}
        fetching={request.isFetching}
        onGenerate={generate}
        onRefresh={refresh}
      />
      {catalogLoading && <p role="status">Loading SKUs and warehouses…</p>}
      {catalogError && (
        <div role="alert">
          <p>Could not load SKUs and warehouses.</p>
          <button
            type="button"
            onClick={() => {
              if (skus.isError) void skus.refetch();
              if (warehouses.isError) void warehouses.refetch();
            }}
          >
            Retry filters
          </button>
        </div>
      )}
      {!catalogError && !catalogLoading && (!skus.data?.length || !warehouses.data?.length) && (
        <p>No SKUs or warehouses are available to forecast.</p>
      )}
      {selectable && !activeScope && <p>Generate a forecast for the selected scope.</p>}
      {activeScope && request.isFetching && <p role="status">Calculating demand forecast…</p>}
      {activeScope && request.isError && (
        <p role="alert">Could not generate the forecast. {parseApiError(request.error).message}</p>
      )}
      {activeScope &&
        request.currentData &&
        !request.isError &&
        !request.isFetching &&
        sku &&
        warehouse && (
          <ForecastResults
            result={request.currentData}
            scopeLabel={`${sku.sku_code} · ${warehouse.code}`}
          />
        )}
    </div>
  );
}
