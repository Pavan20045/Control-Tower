import { useState } from "react";
import { useSelector } from "react-redux";
import { Link, useParams } from "react-router-dom";
import { hasPlannerAccess, selectRole } from "../features/auth/authSlice";
import { useGetLocationQuery, useGetSkusQuery } from "../features/catalog/catalogApi";
import { useGetOpenExceptionCountsQuery } from "../features/exceptions/exceptionsApi";
import { CatalogExceptions } from "../features/catalog/CatalogExceptions";
import { CatalogDetailMetrics } from "../features/catalog/CatalogDetailMetrics";
import { CatalogDetailTabs } from "../features/catalog/CatalogDetailTabs";
import { CatalogInventoryPanel } from "../features/catalog/CatalogInventoryPanel";
import { CatalogReceiptsPanel } from "../features/catalog/CatalogReceiptsPanel";
import { useGetInventoryQuery, useGetReceiptsQuery } from "../features/supply/supplyApi";
import { LocationEditForm } from "../features/catalog/LocationEditForm";
import { ViewState } from "../components/ViewState";
import { parseApiError } from "../utils/errors";

export function LocationDetailPage() {
  const { id } = useParams<{ id: string }>();
  const locId = Number(id);
  const role = useSelector(selectRole);
  const locQuery = useGetLocationQuery(locId, { skip: !Number.isFinite(locId) });
  const skusQuery = useGetSkusQuery();
  const invQuery = useGetInventoryQuery({ location_id: locId }, { skip: !Number.isFinite(locId) });
  const recQuery = useGetReceiptsQuery({}, { skip: !Number.isFinite(locId) });
  const exceptionCounts = useGetOpenExceptionCountsQuery();
  const [tab, setTab] = useState<"inventory" | "receipts" | "exceptions">("inventory");
  const skus = skusQuery.data ?? [];
  const invRows = invQuery.data ?? [];
  const recRows = (recQuery.data ?? []).filter((r) => r.location_id === locId);
  const exceptionCount = exceptionCounts.data?.by_location?.[locId] ?? 0;
  const shownExceptionCount = exceptionCounts.data ? exceptionCount : "—";
  const stockedCount = invRows.filter((i) => i.on_hand_qty > 0).length;
  const activeRecCount = recRows.filter(
    (r) => r.status === "PLANNED" || r.status === "IN_TRANSIT",
  ).length;
  const skuLabel = (id: number) => {
    const s = skus.find((x) => x.id === id);
    return s ? `${s.name} (${s.sku_code})` : `SKU #${id}`;
  };

  const viewState = locQuery.isLoading
    ? ({ status: "loading" } as const)
    : locQuery.isError
      ? ({
          status: "error",
          message: parseApiError(locQuery.error).message,
          onRetry: locQuery.refetch,
        } as const)
      : !locQuery.data
        ? ({ status: "empty", title: "Location not found." } as const)
        : ({
            status: "ready",
            children: (
              <div>
                <CatalogDetailMetrics
                  warehouse={true}
                  items={[
                    { label: "Stocked SKUs", value: stockedCount },
                    { label: "Active receipts", value: activeRecCount },
                    { label: "Exceptions", value: shownExceptionCount, attention: true },
                  ]}
                />
                <CatalogDetailTabs
                  selected={tab}
                  onSelect={setTab}
                  tabs={[
                    ["inventory", `Inventory (${invRows.length})`],
                    ["receipts", `Inbound Receipts (${recRows.length})`],
                    ["exceptions", `Exceptions (${shownExceptionCount})`],
                  ]}
                />

                {tab === "inventory" && (
                  <CatalogInventoryPanel rows={invRows} warehouse={true} labelFor={skuLabel} />
                )}
                {tab === "receipts" && (
                  <CatalogReceiptsPanel rows={recRows} warehouse={true} labelFor={skuLabel} />
                )}
                {tab === "exceptions" && (
                  <CatalogExceptions
                    key={locId}
                    scope={{ location_id: locId }}
                    count={exceptionCounts.data && exceptionCount}
                    emptyTitle="No open exceptions at this warehouse."
                  />
                )}

                <p>
                  <strong>Code:</strong> {locQuery.data.code} | <strong>Version:</strong>{" "}
                  {locQuery.data.version}
                </p>
                {hasPlannerAccess(role) && (
                  <LocationEditForm location={locQuery.data} onConflict={locQuery.refetch} />
                )}
              </div>
            ),
          } as const);

  return (
    <section>
      <p>
        <Link to="/locations">← Back to Locations</Link>
      </p>
      <h1>Location Detail</h1>
      <ViewState state={viewState} />
    </section>
  );
}
