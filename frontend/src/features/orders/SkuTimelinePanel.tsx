import { Link } from "react-router-dom";
import { orderDetailPath } from "./orderPaths";
import { useGetSkuTimelineQuery } from "../catalog/catalogApi";
import { DataTable, type Column } from "../../components/DataTable";
import { ViewState } from "../../components/ViewState";
import type { TimelineEvent } from "../../types/api";
import { parseApiError } from "../../utils/errors";
import { formatDateOnly } from "../../utils/format";

const KIND_LABELS: Record<string, string> = {
  ON_HAND: "On-Hand Supply",
  RECEIPT: "Inbound Receipt",
  ALLOCATION: "Allocated",
  BACKORDER: "Backorder",
};

export function SkuTimelinePanel({
  skuId,
  skuLabel,
  locationIds,
}: {
  skuId: number;
  skuLabel?: string;
  locationIds: number[];
}) {
  const { data, isLoading, isError, error, refetch } = useGetSkuTimelineQuery({
    skuId,
    locationIds,
  });

  const events = data ?? [];
  const latestAtp = events.length > 0 ? events[events.length - 1].running_balance : 0;
  const backorderTotal = events
    .filter((e) => e.kind === "BACKORDER")
    .reduce((sum, e) => sum + Math.abs(e.qty), 0);
  const affectedOrders = new Set(
    events.filter((e) => e.kind === "ALLOCATION" || e.kind === "BACKORDER").map((e) => e.reference),
  ).size;

  const columns: Column<TimelineEvent>[] = [
    {
      key: "reference",
      header: "Order / Ref",
      render: (e) =>
        e.kind === "ALLOCATION" || e.kind === "BACKORDER" ? (
          <Link to={orderDetailPath(e.reference)}>{e.reference}</Link>
        ) : (
          e.reference
        ),
    },
    {
      key: "kind",
      header: "Event",
      render: (e) => (
        <span
          style={{
            color:
              e.kind === "BACKORDER"
                ? "var(--color-danger)"
                : e.kind === "ON_HAND" || e.kind === "RECEIPT"
                  ? "var(--color-success)"
                  : "var(--text-primary)",
            fontWeight: 500,
          }}
        >
          {KIND_LABELS[e.kind] ?? e.kind}
        </span>
      ),
    },
    {
      key: "date",
      header: "Date",
      render: (e) => (e.date ? formatDateOnly(e.date) : "—"),
    },
    {
      key: "qty",
      header: "Outstanding / Qty",
      render: (e) =>
        e.kind === "BACKORDER"
          ? `${Math.abs(e.qty)} units`
          : e.kind === "ON_HAND" || e.kind === "RECEIPT"
            ? `+${e.qty} units`
            : `${Math.abs(e.qty)} units`,
    },
    {
      key: "bal",
      header: "ATP",
      align: "end",
      render: (e) => e.running_balance,
    },
  ];

  return (
    <section
      style={{
        background: "var(--bg-surface)",
        border: "1px solid var(--border-default)",
        borderRadius: 8,
        padding: "1.1rem 1.25rem",
      }}
    >
      <h2 style={{ margin: "0 0 0.2rem", fontSize: "1.05rem" }}>Supply &amp; Demand Timeline</h2>
      <p style={{ margin: "0 0 0.85rem", fontSize: "0.85rem", color: "var(--text-secondary)" }}>
        {skuLabel ?? `SKU #${skuId}`}
      </p>
      {events.length > 0 && (
        <div
          style={{
            display: "grid",
            gridTemplateColumns: "repeat(auto-fit, minmax(150px, 1fr))",
            gap: "0.75rem",
            marginBottom: "0.9rem",
          }}
        >
          <div
            style={{
              padding: "0.65rem 0.75rem",
              border: "1px solid var(--border-default)",
              borderRadius: 8,
              background: "var(--bg-elevated)",
            }}
          >
            <div style={{ fontSize: "0.78rem", color: "var(--text-secondary)" }}>Available ATP</div>
            <strong style={{ fontSize: "1.25rem" }}>{latestAtp}</strong>
          </div>
          <div
            style={{
              padding: "0.65rem 0.75rem",
              border: "1px solid var(--border-default)",
              borderRadius: 8,
              background: "var(--bg-elevated)",
            }}
          >
            <div style={{ fontSize: "0.78rem", color: "var(--text-secondary)" }}>
              Unfulfilled demand
            </div>
            <strong style={{ fontSize: "1.25rem", color: "var(--color-danger)" }}>
              {backorderTotal}
            </strong>
          </div>
          <div
            style={{
              padding: "0.65rem 0.75rem",
              border: "1px solid var(--border-default)",
              borderRadius: 8,
              background: "var(--bg-elevated)",
            }}
          >
            <div style={{ fontSize: "0.78rem", color: "var(--text-secondary)" }}>
              Affected orders
            </div>
            <strong style={{ fontSize: "1.25rem" }}>{affectedOrders}</strong>
          </div>
        </div>
      )}
      {isLoading && <ViewState state={{ status: "loading", label: "Loading timeline..." }} />}
      {isError && (
        <ViewState
          state={{ status: "error", message: parseApiError(error).message, onRetry: refetch }}
        />
      )}
      {!isLoading && !isError && events.length === 0 && (
        <ViewState state={{ status: "empty", title: "No timeline events" }} />
      )}
      {!isLoading && !isError && events.length > 0 && (
        <>
          {(() => {
            const onHand = events
              .filter((e) => e.kind === "ON_HAND")
              .reduce((s, e) => s + Math.max(e.qty, 0), 0);
            const inbound = events
              .filter((e) => e.kind === "RECEIPT")
              .reduce((s, e) => s + Math.max(e.qty, 0), 0);
            const committed = events
              .filter((e) => e.kind === "ALLOCATION")
              .reduce((s, e) => s + Math.abs(e.qty), 0);
            const totalSupply = onHand + inbound;
            const totalDemand = committed + backorderTotal;
            const maxVal = Math.max(totalSupply, totalDemand, 1);
            return (
              <div
                style={{
                  display: "grid",
                  gap: "0.45rem",
                  marginBottom: "0.9rem",
                  padding: "0.75rem",
                  border: "1px solid var(--border-default)",
                  borderRadius: 8,
                  background: "var(--bg-elevated)",
                }}
              >
                <div
                  style={{ display: "flex", justifyContent: "space-between", fontSize: "0.82rem" }}
                >
                  <span>
                    Cumulative supply (On-hand {onHand} + Inbound {inbound})
                  </span>
                  <strong>{totalSupply} units</strong>
                </div>
                <div
                  style={{
                    height: 8,
                    borderRadius: 999,
                    background: "var(--bg-surface)",
                    overflow: "hidden",
                  }}
                >
                  <div
                    style={{
                      width: `${(totalSupply / maxVal) * 100}%`,
                      height: "100%",
                      background: "var(--accent-primary)",
                    }}
                  />
                </div>
                <div
                  style={{ display: "flex", justifyContent: "space-between", fontSize: "0.82rem" }}
                >
                  <span>
                    Total demand (Committed {committed} + Backorder {backorderTotal})
                  </span>
                  <strong>{totalDemand} units</strong>
                </div>
                <div
                  style={{
                    height: 8,
                    borderRadius: 999,
                    background: "var(--bg-surface)",
                    overflow: "hidden",
                  }}
                >
                  <div
                    style={{
                      width: `${(totalDemand / maxVal) * 100}%`,
                      height: "100%",
                      background:
                        backorderTotal > 0 ? "var(--color-danger)" : "var(--color-success)",
                    }}
                  />
                </div>
              </div>
            );
          })()}
          <DataTable
            rows={events}
            columns={columns}
            getRowKey={(e) =>
              `${e.kind}-${e.reference}-${e.date ?? "none"}-${e.qty}-${e.running_balance}`
            }
          />
        </>
      )}
      {backorderTotal > 0 && latestAtp === 0 && (
        <p style={{ margin: "0.75rem 0 0", fontSize: "0.85rem", color: "var(--text-secondary)" }}>
          ⓘ Outstanding demand has no secured supply and cannot currently be fulfilled.
        </p>
      )}
    </section>
  );
}
