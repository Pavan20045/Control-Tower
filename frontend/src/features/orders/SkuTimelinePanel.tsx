import { DataTable, type Column } from "../../components/DataTable";
import { ViewState } from "../../components/ViewState";
import { useGetSkuTimelineQuery } from "../catalog/catalogApi";
import type { TimelineEvent } from "../../types/api";
import { parseApiError } from "../../utils/errors";
import { formatDateOnly, formatNumber } from "../../utils/format";

const COLUMNS: Column<TimelineEvent>[] = [
  { key: "date", header: "Date", render: (e) => formatDateOnly(e.date) },
  { key: "kind", header: "Kind", render: (e) => e.kind },
  { key: "ref", header: "Reference", render: (e) => e.reference },
  { key: "status", header: "Status", render: (e) => e.status },
  { key: "qty", header: "Qty", align: "end", render: (e) => formatNumber(e.qty) },
  { key: "bal", header: "Balance", align: "end", render: (e) => formatNumber(e.running_balance) },
];

export function SkuTimelinePanel({ skuId, locationIds }: { skuId: number; locationIds: number[] }) {
  const { data, isLoading, isError, error, refetch } = useGetSkuTimelineQuery({
    skuId,
    locationIds: locationIds.length > 0 ? locationIds : undefined,
  });

  if (isLoading) return <ViewState state={{ status: "loading", label: "Loading timeline..." }} />;
  if (isError) {
    return (
      <ViewState
        state={{ status: "error", message: parseApiError(error).message, onRetry: refetch }}
      />
    );
  }
  if (!data || data.length === 0) {
    return <ViewState state={{ status: "empty", title: "No timeline events" }} />;
  }
  return (
    <DataTable
      rows={data}
      columns={COLUMNS}
      getRowKey={(e) => `${e.kind}-${e.reference}-${e.date ?? "bo"}-${e.location_id ?? "none"}`}
      caption={`SKU #${skuId} Supply/Demand Timeline`}
    />
  );
}
