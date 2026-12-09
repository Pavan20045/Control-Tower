import { useMemo, useState } from "react";
import { useSelector } from "react-redux";
import { DataTable, type Column } from "../../components/DataTable";
import { FilterBar } from "../../components/FilterBar";
import { FormField } from "../../components/FormField";
import { ViewState } from "../../components/ViewState";
import type { InventoryBalance } from "../../types/api";
import { parseApiError } from "../../utils/errors";
import { formatDateTime, formatNumber } from "../../utils/format";
import { selectIsPlanner } from "../auth/authSlice";
import { useGetLocationsQuery, useGetSkusQuery } from "../catalog/catalogApi";
import { AdjustInventoryDialog } from "./AdjustInventoryDialog";
import { useGetInventoryQuery } from "./supplyApi";

export function InventoryTab() {
  const isPlanner = useSelector(selectIsPlanner);
  const [skuFilter, setSkuFilter] = useState("");
  const [locFilter, setLocFilter] = useState("");
  const [adjustTarget, setAdjustTarget] = useState<InventoryBalance | null | undefined>(undefined);

  const { data: skus = [] } = useGetSkusQuery();
  const { data: locations = [] } = useGetLocationsQuery();
  const { data, isLoading, isError, error, refetch } = useGetInventoryQuery({
    sku_id: skuFilter ? Number(skuFilter) : undefined,
    location_id: locFilter ? Number(locFilter) : undefined,
  });

  const skuMap = useMemo(() => new Map(skus.map((s) => [s.id, s])), [skus]);
  const locMap = useMemo(() => new Map(locations.map((l) => [l.id, l])), [locations]);

  const columns: Column<InventoryBalance>[] = [
    {
      key: "sku_code",
      header: "SKU Code",
      render: (b) => skuMap.get(b.sku_id)?.sku_code ?? `#${b.sku_id}`,
    },
    {
      key: "sku_name",
      header: "SKU Name",
      render: (b) => skuMap.get(b.sku_id)?.name ?? "—",
    },
    {
      key: "location",
      header: "Location",
      render: (b) => locMap.get(b.location_id)?.code ?? `#${b.location_id}`,
    },
    {
      key: "on_hand",
      header: "On-Hand",
      align: "end",
      render: (b) => formatNumber(b.on_hand_qty),
    },
    {
      key: "updated",
      header: "Updated",
      render: (b) => formatDateTime(b.updated_at),
    },
    ...(isPlanner
      ? [
          {
            key: "actions",
            header: "Actions",
            render: (b: InventoryBalance) => (
              <button type="button" onClick={() => setAdjustTarget(b)}>
                Adjust
              </button>
            ),
          },
        ]
      : []),
  ];

  return (
    <div>
      <FilterBar>
        <FormField id="inv-sku" label="SKU">
          <select id="inv-sku" value={skuFilter} onChange={(e) => setSkuFilter(e.target.value)}>
            <option value="">All SKUs</option>
            {skus.map((s) => (
              <option key={s.id} value={s.id}>
                {s.sku_code}
              </option>
            ))}
          </select>
        </FormField>
        <FormField id="inv-loc" label="Location">
          <select id="inv-loc" value={locFilter} onChange={(e) => setLocFilter(e.target.value)}>
            <option value="">All Locations</option>
            {locations.map((l) => (
              <option key={l.id} value={l.id}>
                {l.code}
              </option>
            ))}
          </select>
        </FormField>
        {isPlanner && (
          <button type="button" onClick={() => setAdjustTarget(null)}>
            + Adjust New Balance
          </button>
        )}
      </FilterBar>

      {isLoading && <ViewState state={{ status: "loading", label: "Loading inventory..." }} />}
      {isError && (
        <ViewState
          state={{ status: "error", message: parseApiError(error).message, onRetry: refetch }}
        />
      )}
      {!isLoading && !isError && data && data.length === 0 && (
        <ViewState state={{ status: "empty", title: "No inventory balances found" }} />
      )}
      {!isLoading && !isError && data && data.length > 0 && (
        <ViewState
          state={{
            status: "ready",
            children: <DataTable rows={data} columns={columns} getRowKey={(b) => b.id} />,
          }}
        />
      )}

      {adjustTarget !== undefined && (
        <AdjustInventoryDialog
          open
          initialBalance={adjustTarget}
          onClose={() => setAdjustTarget(undefined)}
          onConflict={refetch}
        />
      )}
    </div>
  );
}
