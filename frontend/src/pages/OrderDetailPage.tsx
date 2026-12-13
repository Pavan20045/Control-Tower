import { SignInNotice, useReviewerSignIn } from "../features/auth/ReviewerAccess";
import { useRef, useState } from "react";
import { useSelector } from "react-redux";
import { skipToken } from "@reduxjs/toolkit/query";
import { Link, Navigate, useLocation } from "react-router-dom";
import { orderDetailPath, readOrderReference } from "../features/orders/orderPaths";
import { DataTable, type Column } from "../components/DataTable";
import { Dialog } from "../components/Dialog";
import { FormField } from "../components/FormField";
import { StatusText } from "../components/StatusText";
import { ViewState } from "../components/ViewState";
import { useGetLocationsQuery, useGetSkusQuery } from "../features/catalog/catalogApi";
import { selectIsGuest, selectIsPlanner } from "../features/auth/authSlice";
import { OverrideDateDialog } from "../features/orders/OverrideDateDialog";
import { ReassignDialog } from "../features/orders/ReassignDialog";
import { AddOrderLineDialog } from "../features/orders/AddOrderLineDialog";
import { EditOrderLineDialog } from "../features/orders/EditOrderLineDialog";
import { SplitShipmentDialog } from "../features/exceptions/SplitShipmentDialog";
import {
  canEditOrderLines,
  getAllowedOrderActions,
  getOutstandingUnits,
  getShipmentReadiness,
} from "../features/orders/orderSelectors";
import {
  useCancelOrderMutation,
  useConfirmOrderMutation,
  useDeleteOrderLineMutation,
  useGenerateCustomerMessageMutation,
  useGetOrderCommunicationsQuery,
  useGetOrderQuery,
  useReleaseOrderMutation,
  useSaveOrderCommunicationMutation,
} from "../features/orders/ordersApi";
import { SkuTimelinePanel } from "../features/orders/SkuTimelinePanel";
import { useIdempotentKey } from "../hooks/useIdempotentMutation";
import type { OrderLineDetail, Shipment } from "../types/api";
import { parseApiError } from "../utils/errors";
import { formatDateOnly, formatDateTime, formatNumber } from "../utils/format";
import styles from "./OrderDetailPage.module.css";

export function OrderDetailPage() {
  const location = useLocation();
  const reference = readOrderReference(location.pathname, location.search);
  const isPlanner = useSelector(selectIsPlanner);
  const isGuest = useSelector(selectIsGuest);
  const signIn = useReviewerSignIn();
  const {
    currentData: order,
    isFetching,
    isError,
    error,
    refetch,
  } = useGetOrderQuery(reference ?? skipToken);
  const { data: skus = [] } = useGetSkusQuery();
  const { data: locations = [] } = useGetLocationsQuery();
  const skuLabel = (id: number) => {
    const s = skus.find((x) => x.id === id);
    return s ? `${s.name} (${s.sku_code})` : `SKU #${id}`;
  };

  const [confirmOrder, { isLoading: confirming }] = useConfirmOrderMutation();
  const [releaseOrder, { isLoading: releasing }] = useReleaseOrderMutation();
  const [showShipDialog, setShowShipDialog] = useState(false);
  const [addLineOpen, setAddLineOpen] = useState(false);
  const [editLine, setEditLine] = useState<OrderLineDetail | null>(null);
  const [deleteLine] = useDeleteOrderLineMutation();
  const [commOpen, setCommOpen] = useState(false);
  const [commDraft, setCommDraft] = useState("");
  const [commErr, setCommErr] = useState<string | null>(null);
  const [commCopied, setCommCopied] = useState(false);
  const [generateMessage, { isLoading: generatingMsg }] = useGenerateCustomerMessageMutation();
  const [saveCommunication, { isLoading: savingComm }] = useSaveOrderCommunicationMutation();
  const { getKey: getCommunicationKey, renewKey: renewCommunicationKey } = useIdempotentKey();
  const { data: communications = [] } = useGetOrderCommunicationsQuery(
    !isGuest && order ? order.id : skipToken,
  );
  const [cancelOrder, { isLoading: canceling }] = useCancelOrderMutation();
  const { getKey, renewKey } = useIdempotentKey();

  const [actionError, setActionError] = useState<string | null>(null);
  const [cancelOpen, setCancelOpen] = useState(false);
  const [cancelReason, setCancelReason] = useState("");
  const [reassignLineId, setReassignLineId] = useState<number | null>(null);
  const [overrideLineId, setOverrideLineId] = useState<number | null>(null);
  const [timelineLineId, setTimelineLineId] = useState<number | null>(null);
  const timelineRef = useRef<HTMLDivElement>(null);

  if (reference !== undefined && isFetching && !order)
    return <ViewState state={{ status: "loading", label: "Loading order..." }} />;
  if (isError && parseApiError(error).status !== 404) {
    return (
      <ViewState
        state={{ status: "error", message: parseApiError(error).message, onRetry: refetch }}
      />
    );
  }
  if (!order || (isError && parseApiError(error).status === 404)) {
    return (
      <>
        <ViewState state={{ status: "empty", title: "Order not found" }} />
        <Link to="/orders">Back to orders</Link>
      </>
    );
  }
  if (reference !== order.order_number) {
    return <Navigate to={orderDetailPath(order.order_number) + location.hash} replace />;
  }

  const allowed = getAllowedOrderActions(order.status, isPlanner);
  const canEditLines = canEditOrderLines(order.status, isPlanner);
  const { shippable, canFill } = getShipmentReadiness(order);
  const shipmentMode = allowed.includes("ship") && canFill ? "ship" : "split";
  const outstanding = (l: OrderLineDetail) =>
    order.status === "CANCELED" ? 0 : getOutstandingUnits(l);

  const runAction = async (fn: () => Promise<unknown>) => {
    setActionError(null);
    try {
      await fn();
      renewKey();
    } catch (err) {
      const parsed = parseApiError(err);
      setActionError(parsed.message);
      if (parsed.status === 409) refetch();
    }
  };

  const columns: Column<OrderLineDetail>[] = [
    { key: "sku", header: "Product", render: (l) => skuLabel(l.sku_id) },
    { key: "req", header: "Ordered", align: "end", render: (l) => formatNumber(l.requested_qty) },
    { key: "shipped", header: "Shipped", align: "end", render: (l) => formatNumber(l.shipped_qty) },
    {
      key: "outstanding",
      header: "Outstanding",
      align: "end",
      render: (l) => formatNumber(outstanding(l)),
    },
    {
      key: "alloc",
      header: "Allocated",
      align: "end",
      render: (l) => formatNumber(l.plan?.allocated_qty ?? 0),
    },
    {
      key: "bo",
      header: "Backordered",
      align: "end",
      render: (l) => formatNumber(l.plan?.backordered_qty ?? 0),
    },
    {
      key: "promise",
      header: "Promised",
      render: (l) => (
        <span>
          {formatDateOnly(l.effective_promise)}{" "}
          {l.plan?.is_preview && <StatusText value="Preview" />}
        </span>
      ),
    },
    { key: "reason", header: "Promise Reason", render: (l) => l.plan?.promise_reason ?? "—" },
    {
      key: "actions",
      header: "Actions",
      render: (l) => (
        <div className={styles.rowBtns}>
          <button
            type="button"
            onClick={async () => {
              if (isGuest) {
                signIn();
                return;
              }
              setCommOpen(true);
              setCommErr(null);
              setCommCopied(false);
              try {
                const res = await generateMessage(order.id).unwrap();
                renewCommunicationKey();
                setCommDraft(res.message);
              } catch (err) {
                setCommErr(parseApiError(err).message);
              }
            }}
          >
            Generate Customer Message
          </button>
          <button
            type="button"
            onClick={() => {
              setTimelineLineId(l.id);
              timelineRef.current?.scrollIntoView({ behavior: "smooth", block: "start" });
            }}
          >
            Timeline
          </button>
          {isPlanner && (
            <>
              <button type="button" onClick={() => setReassignLineId(l.id)}>
                Reassign
              </button>
              <button type="button" onClick={() => setOverrideLineId(l.id)}>
                Override Date
              </button>
            </>
          )}
          {canEditLines && !l.canceled_at && (
            <>
              <button type="button" onClick={() => setEditLine(l)}>
                Edit Qty
              </button>
              {l.shipped_qty === 0 && order.lines.length > 1 && (
                <button
                  type="button"
                  onClick={() =>
                    runAction(() =>
                      deleteLine({
                        orderId: order.id,
                        lineId: l.id,
                        version: order.version,
                      }).unwrap(),
                    )
                  }
                >
                  Remove
                </button>
              )}
            </>
          )}
        </div>
      ),
    },
  ];

  const activeTimeline = order.lines.find((l) => l.id === timelineLineId) ?? order.lines[0] ?? null;
  const tlLocs = activeTimeline
    ? Array.from(
        new Set(
          [activeTimeline.plan?.planned_location_id, activeTimeline.preferred_location_id].filter(
            (x): x is number => x !== null && x !== undefined,
          ),
        ),
      )
    : [];

  const totalRequested = order.lines.reduce((s, l) => s + l.requested_qty, 0);
  const totalOutstanding = order.lines.reduce((s, l) => s + outstanding(l), 0);
  const totalShipped = order.lines.reduce((s, l) => s + l.shipped_qty, 0);
  const totalAllocated = order.lines.reduce((s, l) => s + (l.plan?.allocated_qty ?? 0), 0);
  const totalBackordered = order.lines.reduce((s, l) => s + (l.plan?.backordered_qty ?? 0), 0);
  const shippedPct =
    totalRequested > 0 ? Math.round((totalShipped / totalRequested) * 1000) / 10 : 0;
  const allocPct = totalRequested > 0 ? (totalAllocated / totalRequested) * 100 : 0;
  const boPct = totalRequested > 0 ? (totalBackordered / totalRequested) * 100 : 0;
  const promisedDate = order.lines.find((l) => l.effective_promise)?.effective_promise ?? null;

  type ShipmentRow = Shipment & { skuId: number };
  const shipments = order.lines
    .flatMap((line) =>
      (line.shipments ?? []).map((shipment) => ({ ...shipment, skuId: line.sku_id })),
    )
    .sort((a, b) => b.shipped_at.localeCompare(a.shipped_at) || b.id - a.id);
  const shipmentColumns: Column<ShipmentRow>[] = [
    { key: "sku", header: "Product", render: (row) => skuLabel(row.skuId) },
    { key: "qty", header: "Shipped", align: "end", render: (row) => formatNumber(row.qty) },
    {
      key: "warehouse",
      header: "Dispatch warehouse",
      render: (row) => {
        const warehouse = locations.find((entry) => entry.id === row.location_id);
        return warehouse
          ? `${warehouse.name} (${warehouse.code})`
          : `Warehouse #${row.location_id}`;
      },
    },
    { key: "date", header: "Dispatched at", render: (row) => formatDateTime(row.shipped_at) },
    { key: "actor", header: "Recorded by", render: (row) => row.actor },
  ];

  return (
    <div className={styles.page}>
      <Link to="/orders" className={styles.backLink}>
        ← Orders / {order.order_number}
      </Link>
      <div className={styles.headerCard}>
        <div className={styles.headerTop}>
          <div>
            <h1 className={styles.title}>{order.order_number}</h1>
            <p className={styles.sub}>
              {order.customer_name} · <StatusText value={order.priority} /> ·{" "}
              <StatusText value={order.status} /> · Risk: {formatNumber(order.order_risk)}
            </p>
          </div>
        </div>
        <div className={styles.headerDates}>
          <div>
            <div className={styles.dateLabel}>Requested ship date</div>
            <div className={styles.dateVal}>{formatDateOnly(order.requested_ship_date)}</div>
          </div>
          <div>
            <div className={styles.dateLabel}>Promised ship date</div>
            <div className={styles.dateVal}>{formatDateOnly(promisedDate)}</div>
          </div>
        </div>
      </div>

      <div className={styles.kpiGrid}>
        <div className={styles.kpiCard}>
          <div className={styles.kpiVal}>{formatNumber(totalRequested)}</div>
          <div className={styles.kpiLabel}>Ordered</div>
        </div>
        <div className={styles.kpiCard}>
          <div className={styles.kpiVal} style={{ color: "var(--color-success)" }}>
            {formatNumber(totalShipped)}
          </div>
          <div className={styles.kpiLabel}>Shipped</div>
        </div>
        <div className={styles.kpiCard}>
          <div className={styles.kpiVal}>{formatNumber(totalOutstanding)}</div>
          <div className={styles.kpiLabel}>Outstanding</div>
        </div>
        <div className={styles.kpiCard}>
          <div className={styles.kpiVal} style={{ color: "var(--accent-primary)" }}>
            {formatNumber(totalAllocated)}
          </div>
          <div className={styles.kpiLabel}>Allocated</div>
        </div>
        <div className={styles.kpiCard}>
          <div className={styles.kpiVal} style={{ color: "var(--color-danger)" }}>
            {formatNumber(totalBackordered)}
          </div>
          <div className={styles.kpiLabel}>Backordered</div>
        </div>
      </div>

      <div className={styles.progressCard}>
        <div className={styles.progressHeader}>
          <span>Fulfillment progress</span>
          <span>{shippedPct}% shipped</span>
        </div>
        <div className={styles.progressTrack}>
          {totalShipped > 0 && (
            <div
              className={styles.progressShipped}
              style={{ width: `${(totalShipped / Math.max(totalRequested, 1)) * 100}%` }}
            />
          )}
          {totalAllocated > 0 && (
            <div className={styles.progressAlloc} style={{ width: `${allocPct}%` }} />
          )}
          {totalBackordered > 0 && (
            <div className={styles.progressBackorder} style={{ width: `${boPct}%` }} />
          )}
        </div>
        <div className={styles.progressLegend}>
          <span>{formatNumber(totalShipped)} shipped</span>
          <span>{formatNumber(totalAllocated)} allocated</span>
          <span>{formatNumber(totalBackordered)} backordered</span>
        </div>
      </div>

      {order.order_risk > 0 && (
        <div className={styles.riskBanner}>
          <div>
            <div className={styles.riskTitle}>Fulfillment at risk</div>
            <div>
              {totalBackordered > 0
                ? `${formatNumber(totalBackordered)} units remain backordered.`
                : "Active fulfillment exception detected on this order."}
            </div>
          </div>
        </div>
      )}
      <div className={styles.rowBtns}>
        <button
          type="button"
          onClick={async () => {
            if (isGuest) {
              signIn();
              return;
            }
            setCommOpen(true);
            setCommErr(null);
            setCommCopied(false);
            try {
              const res = await generateMessage(order.id).unwrap();
              renewCommunicationKey();
              setCommDraft(res.message);
            } catch (err) {
              setCommErr(parseApiError(err).message);
            }
          }}
        >
          Generate Customer Message
        </button>
        {allowed.includes("confirm") && (
          <button
            type="button"
            disabled={confirming}
            onClick={() =>
              runAction(() =>
                confirmOrder({
                  id: order.id,
                  version: order.version,
                  idempotencyKey: getKey(),
                }).unwrap(),
              )
            }
          >
            {confirming ? "Confirming..." : "Confirm"}
          </button>
        )}
        {allowed.includes("release") && (
          <button
            type="button"
            disabled={releasing}
            onClick={() =>
              runAction(() =>
                releaseOrder({
                  id: order.id,
                  version: order.version,
                  idempotencyKey: getKey(),
                }).unwrap(),
              )
            }
          >
            {releasing ? "Releasing..." : "Release"}
          </button>
        )}
        {(allowed.includes("ship") || allowed.includes("split")) && (
          <button
            type="button"
            disabled={shippable <= 0}
            title={shippable <= 0 ? "No allocated on-hand stock ready to ship" : undefined}
            onClick={() => setShowShipDialog(true)}
          >
            {shipmentMode === "ship" ? "Ship" : "Split Shipment"}
          </button>
        )}
        {canEditLines && (
          <button type="button" onClick={() => setAddLineOpen(true)}>
            Add Line
          </button>
        )}
        {allowed.includes("cancel") && (
          <button type="button" onClick={() => setCancelOpen(true)}>
            Cancel Order
          </button>
        )}
      </div>

      {actionError && (
        <p className={styles.errorBanner} role="alert">
          {actionError}
        </p>
      )}

      <DataTable
        rows={order.lines}
        columns={columns}
        getRowKey={(l) => l.id}
        caption="Order Lines"
      />

      <section aria-labelledby="shipment-history-heading">
        <h2 id="shipment-history-heading">Shipment history</h2>
        <p>
          Completed dispatches are historical. The timeline below uses current stock and demand.
        </p>
        {shipments.length > 0 ? (
          <DataTable
            rows={shipments}
            columns={shipmentColumns}
            getRowKey={(shipment) => shipment.id}
            caption="Completed shipments"
          />
        ) : (
          <p>No completed shipments recorded.</p>
        )}
      </section>

      {activeTimeline && (
        <div ref={timelineRef}>
          <SkuTimelinePanel
            skuId={activeTimeline.sku_id}
            skuLabel={skuLabel(activeTimeline.sku_id)}
            locationIds={tlLocs}
          />
        </div>
      )}

      <section aria-label="Order communication history">
        <h2>Order communication history</h2>
        {isGuest ? (
          <SignInNotice>Sign in to view saved messages and generate a customer draft.</SignInNotice>
        ) : communications.length === 0 ? (
          <p>No saved communications.</p>
        ) : (
          <ul>
            {communications.map((c) => (
              <li key={c.id}>
                <strong>{c.created_by}</strong> ({formatDateTime(c.created_at)}): {c.message}
              </li>
            ))}
          </ul>
        )}
      </section>

      <Dialog open={cancelOpen} title="Cancel Order" onClose={() => setCancelOpen(false)}>
        <FormField id="cancel-reason" label="Cancellation Reason">
          <input
            id="cancel-reason"
            type="text"
            value={cancelReason}
            onChange={(e) => setCancelReason(e.target.value)}
          />
        </FormField>
        <div className={styles.rowBtns} style={{ marginBlockStart: "1rem" }}>
          <button type="button" onClick={() => setCancelOpen(false)}>
            Close
          </button>
          <button
            type="button"
            disabled={canceling || !cancelReason.trim()}
            onClick={() =>
              runAction(async () => {
                await cancelOrder({
                  id: order.id,
                  version: order.version,
                  reason: cancelReason.trim(),
                  idempotencyKey: getKey(),
                }).unwrap();
                setCancelOpen(false);
              })
            }
          >
            {canceling ? "Canceling..." : "Confirm Cancel"}
          </button>
        </div>
      </Dialog>

      {reassignLineId !== null && (
        <ReassignDialog
          open
          orderId={order.id}
          orderVersion={order.version}
          lineId={reassignLineId}
          onClose={() => setReassignLineId(null)}
        />
      )}
      {overrideLineId !== null && (
        <OverrideDateDialog
          open
          orderId={order.id}
          orderVersion={order.version}
          lineId={overrideLineId}
          onClose={() => setOverrideLineId(null)}
        />
      )}
      {showShipDialog && (
        <SplitShipmentDialog
          open={showShipDialog}
          orderId={order.id}
          mode={shipmentMode}
          onClose={() => setShowShipDialog(false)}
        />
      )}
      {addLineOpen && (
        <AddOrderLineDialog
          open={addLineOpen}
          orderId={order.id}
          orderVersion={order.version}
          onClose={() => setAddLineOpen(false)}
        />
      )}
      {editLine && (
        <EditOrderLineDialog
          open={Boolean(editLine)}
          orderId={order.id}
          orderVersion={order.version}
          line={editLine}
          onClose={() => setEditLine(null)}
        />
      )}
      <Dialog
        open={commOpen}
        title={`Customer Message Draft — ${order.order_number}`}
        onClose={() => setCommOpen(false)}
      >
        <div style={{ display: "flex", flexDirection: "column", gap: "0.75rem" }}>
          <p style={{ margin: 0, fontSize: "0.875rem", color: "var(--text-muted)" }}>
            Advisory draft based on completed shipments, remaining supply, and current risks.
          </p>
          <textarea
            rows={8}
            value={commDraft}
            onChange={(e) => {
              renewCommunicationKey();
              setCommDraft(e.target.value);
            }}
            disabled={generatingMsg}
            style={{ width: "100%", padding: "0.6rem", borderRadius: 8 }}
          />
          {commErr && (
            <p role="alert" style={{ color: "var(--color-danger)" }}>
              {commErr}
            </p>
          )}
          <div
            style={{ display: "flex", gap: "0.5rem", justifyContent: "flex-end", flexWrap: "wrap" }}
          >
            <button
              type="button"
              disabled={generatingMsg}
              onClick={async () => {
                setCommErr(null);
                setCommCopied(false);
                try {
                  const res = await generateMessage(order.id).unwrap();
                  renewCommunicationKey();
                  setCommDraft(res.message);
                } catch (err) {
                  setCommErr(parseApiError(err).message);
                }
              }}
            >
              {generatingMsg ? "Generating..." : "Regenerate"}
            </button>
            <button
              type="button"
              disabled={!commDraft.trim()}
              onClick={async () => {
                await navigator.clipboard?.writeText(commDraft);
                setCommCopied(true);
              }}
            >
              {commCopied ? "Copied" : "Copy"}
            </button>
            {isPlanner || import.meta.env.DEV ? (
              <button
                type="button"
                disabled={savingComm || !commDraft.trim()}
                onClick={async () => {
                  setCommErr(null);
                  try {
                    await saveCommunication({
                      orderId: order.id,
                      message: commDraft.trim(),
                      idempotencyKey: getCommunicationKey(),
                    }).unwrap();
                    renewCommunicationKey();
                    setCommOpen(false);
                  } catch (err) {
                    setCommErr(parseApiError(err).message);
                  }
                }}
              >
                {savingComm ? "Saving..." : "Save Message"}
              </button>
            ) : (
              <span>
                Support can copy drafts. Planner access is required to save to order history.
              </span>
            )}
            <button type="button" onClick={() => setCommOpen(false)}>
              Cancel
            </button>
          </div>
          {communications.length > 0 && (
            <div style={{ borderTop: "1px solid var(--border-default)", paddingTop: "0.75rem" }}>
              <strong style={{ fontSize: "0.875rem" }}>Saved Communications</strong>
              <ul style={{ margin: "0.5rem 0 0", paddingLeft: "1.1rem", fontSize: "0.85rem" }}>
                {communications.slice(0, 3).map((c) => (
                  <li key={c.id} style={{ marginBottom: "0.35rem" }}>
                    <span>{c.created_by}</span> ({formatDateTime(c.created_at)}):{" "}
                    <span>{c.message.slice(0, 120)}</span>
                  </li>
                ))}
              </ul>
            </div>
          )}
        </div>
      </Dialog>
    </div>
  );
}
