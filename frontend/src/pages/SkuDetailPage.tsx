import { useState } from "react";
import { useSelector } from "react-redux";
import { Link, useParams } from "react-router-dom";
import { hasPlannerAccess, selectRole } from "../features/auth/authSlice";
import { SkuShortageInsights } from "../features/catalog/SkuShortageInsights";
import { useGetLocationsQuery, useGetSkuQuery } from "../features/catalog/catalogApi";
import { useGetOpenExceptionCountsQuery } from "../features/exceptions/exceptionsApi";
import { CatalogExceptions } from "../features/catalog/CatalogExceptions";
import { CatalogDetailMetrics } from "../features/catalog/CatalogDetailMetrics";
import { CatalogDetailTabs } from "../features/catalog/CatalogDetailTabs";
import { CatalogInventoryPanel } from "../features/catalog/CatalogInventoryPanel";
import { CatalogReceiptsPanel } from "../features/catalog/CatalogReceiptsPanel";
import { useGetInventoryQuery, useGetReceiptsQuery } from "../features/supply/supplyApi";
import { SkuTimelinePanel } from "../features/orders/SkuTimelinePanel";
import { SkuEditForm } from "../features/catalog/SkuEditForm";
import { ViewState } from "../components/ViewState";
import { parseApiError } from "../utils/errors";

export function SkuDetailPage() {
  const { id } = useParams<{ id: string }>();
  const skuId = Number(id);
  const role = useSelector(selectRole);
  const skuQuery = useGetSkuQuery(skuId, { skip: !Number.isFinite(skuId) });
  const locsQuery = useGetLocationsQuery();
  const invQuery = useGetInventoryQuery({ sku_id: skuId }, { skip: !Number.isFinite(skuId) });
  const recQuery = useGetReceiptsQuery({ sku_id: skuId }, { skip: !Number.isFinite(skuId) });
  const exceptionCounts = useGetOpenExceptionCountsQuery();
  const [tab, setTab] = useState<"inventory" | "receipts" | "timeline" | "exceptions">("inventory");
  const locs = locsQuery.data ?? [];
  const invRows = invQuery.data ?? [];
  const recRows = recQuery.data ?? [];
  const exceptionCount = exceptionCounts.data?.by_sku?.[skuId] ?? 0;
  const shownExceptionCount = exceptionCounts.data ? exceptionCount : "—";
  const totalOnHand = invRows.reduce((sum, r) => sum + r.on_hand_qty, 0);
  const locName = (id: number) => {
    const l = locs.find((x) => x.id === id);
    return l ? `${l.name} (${l.code})` : `Location #${id}`;
  };

  const viewState = skuQuery.isLoading
    ? ({ status: "loading" } as const)
    : skuQuery.isError
      ? ({
          status: "error",
          message: parseApiError(skuQuery.error).message,
          onRetry: skuQuery.refetch,
        } as const)
      : !skuQuery.data
        ? ({ status: "empty", title: "SKU not found." } as const)
        : ({
            status: "ready",
            children: (
              <div>
                <p>
                  <strong>Code:</strong> {skuQuery.data.sku_code} | <strong>Version:</strong>{" "}
                  {skuQuery.data.version}
                </p>
                {hasPlannerAccess(role) && (
                  <SkuEditForm sku={skuQuery.data} onConflict={skuQuery.refetch} />
                )}
                <div
                  style={{
                    background: "linear-gradient(135deg, #3e362e, #2f2822)",
                    color: "#ffffff",
                    padding: "1.25rem 1.5rem",
                    borderRadius: 12,
                    marginBottom: "1rem",
                  }}
                >
                  <h2 style={{ margin: 0 }}>{skuQuery.data.name}</h2>
                  <div style={{ fontSize: "0.88rem", color: "#d6ccc2", marginTop: "0.25rem" }}>
                    {skuQuery.data.sku_code} · Lead time: {skuQuery.data.lead_time_days} days
                  </div>
                </div>

                <CatalogDetailMetrics
                  warehouse={false}
                  items={[
                    { label: "Physical stock", value: totalOnHand },
                    { label: "Inbound receipts", value: recRows.length },
                    { label: "Exceptions", value: shownExceptionCount, attention: true },
                  ]}
                />
                <CatalogDetailTabs
                  selected={tab}
                  onSelect={setTab}
                  tabs={[
                    ["inventory", `Inventory (${invRows.length})`],
                    ["receipts", `Inbound Receipts (${recRows.length})`],
                    ["timeline", "ATP Timeline"],
                    ["exceptions", `Exceptions (${shownExceptionCount})`],
                  ]}
                />

                {tab === "inventory" && (
                  <CatalogInventoryPanel rows={invRows} warehouse={false} labelFor={locName} />
                )}
                {tab === "receipts" && (
                  <CatalogReceiptsPanel rows={recRows} warehouse={false} labelFor={locName} />
                )}
                {tab === "timeline" && (
                  <SkuTimelinePanel
                    skuId={skuQuery.data.id}
                    skuLabel={`${skuQuery.data.name} (${skuQuery.data.sku_code})`}
                    locationIds={[]}
                  />
                )}

                {tab === "exceptions" && (
                  <CatalogExceptions
                    key={skuId}
                    scope={{ sku_id: skuId }}
                    count={exceptionCounts.data && exceptionCount}
                    emptyTitle="No open exceptions for this SKU."
                  />
                )}
              </div>
            ),
          } as const);

  return (
    <section>
      <p>
        <Link to="/skus">← Back to SKUs</Link>
      </p>
      <h1>SKU Detail</h1>
      <SkuShortageInsights skuId={skuId} />
      <ViewState state={viewState} />
    </section>
  );
}
