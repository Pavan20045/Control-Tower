import { useRef, useState } from "react";
import { useSelector } from "react-redux";
import { useParams } from "react-router-dom";
import { DataTable, type Column } from "../components/DataTable";
import { Dialog } from "../components/Dialog";
import { FormField } from "../components/FormField";
import { StatusText } from "../components/StatusText";
import { ViewState } from "../components/ViewState";
import { selectIsPlanner } from "../features/auth/authSlice";
import { OverrideDateDialog, ReassignDialog } from "../features/orders/LineActionsDialogs";
import { AddOrderLineDialog, EditOrderLineDialog } from "../features/orders/OrderLineDialogs";
import { SplitShipmentDialog } from "../features/exceptions/ExceptionDialogs";
import { getAllowedOrderActions } from "../features/orders/orderSelectors";
import {
  useCancelOrderMutation,
  useConfirmOrderMutation,
  useDeleteOrderLineMutation,
  useGetOrderQuery,
  useReleaseOrderMutation,
} from "../features/orders/ordersApi";
import { SkuTimelinePanel } from "../features/orders/SkuTimelinePanel";
import { useIdempotentKey } from "../hooks/useIdempotentMutation";
import type { OrderLineDetail } from "../types/api";
import { parseApiError } from "../utils/errors";
import { formatDateOnly, formatNumber } from "../utils/format";
import styles from "./OrderDetailPage.module.css";

export function OrderDetailPage() {
  const { id } = useParams<{ id: string }>();
  const orderId = Number(id);
  const isPlanner = useSelector(selectIsPlanner);
  const { data: order, isLoading, isError, error, refetch } = useGetOrderQuery(orderId);

  const [confirmOrder, { isLoading: confirming }] = useConfirmOrderMutation();
  const [releaseOrder, { isLoading: releasing }] = useReleaseOrderMutation();
  const [showShipDialog, setShowShipDialog] = useState(false);
  const [addLineOpen, setAddLineOpen] = useState(false);
  const [editLine, setEditLine] = useState<OrderLineDetail | null>(null);
  const [deleteLine] = useDeleteOrderLineMutation();
  const [cancelOrder, { isLoading: canceling }] = useCancelOrderMutation();
  const { getKey, renewKey } = useIdempotentKey();

  const [actionError, setActionError] = useState<string | null>(null);
  const [cancelOpen, setCancelOpen] = useState(false);
  const [cancelReason, setCancelReason] = useState("");
  const [reassignLineId, setReassignLineId] = useState<number | null>(null);
  const [overrideLineId, setOverrideLineId] = useState<number | null>(null);
  const [timelineLine, setTimelineLine] = useState<OrderLineDetail | null>(null);
  const timelineRef = useRef<HTMLDivElement>(null);

  if (isLoading) return <ViewState state={{ status: "loading", label: "Loading order..." }} />;
  if (isError) {
    return (
      <ViewState
        state={{ status: "error", message: parseApiError(error).message, onRetry: refetch }}
      />
    );
  }
  if (!order) return <ViewState state={{ status: "empty", title: "Order not found" }} />;

  const allowed = getAllowedOrderActions(order.status, isPlanner);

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
    { key: "sku", header: "SKU", render: (l) => `#${l.sku_id}` },
    { key: "req", header: "Requested", align: "end", render: (l) => formatNumber(l.requested_qty) },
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
    { key: "shipped", header: "Shipped", align: "end", render: (l) => formatNumber(l.shipped_qty) },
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
            onClick={() => {
              setTimelineLine(l);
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
          {showShipDialog && (
            <SplitShipmentDialog
              open={showShipDialog}
              orderId={order.id}
              onClose={() => setShowShipDialog(false)}
            />
          )}
        </div>
      ),
    },
  ];

  const activeTimeline = timelineLine ?? order.lines[0] ?? null;
  const tlLocs = activeTimeline
    ? Array.from(
        new Set(
          [activeTimeline.plan?.planned_location_id, activeTimeline.preferred_location_id].filter(
            (x): x is number => x !== null && x !== undefined,
          ),
        ),
      )
    : [];

  return (
    <div className={styles.page}>
      <div className={styles.headerCard}>
        <div>
          <h1 className={styles.title}>{order.order_number}</h1>
          <p className={styles.sub}>
            {order.customer_name} · <StatusText value={order.priority} /> ·{" "}
            <StatusText value={order.status} /> · Risk: {formatNumber(order.order_risk)}
          </p>
          {showShipDialog && (
            <SplitShipmentDialog
              open={showShipDialog}
              orderId={order.id}
              onClose={() => setShowShipDialog(false)}
            />
          )}
        </div>
        <div className={styles.rowBtns}>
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
            <button type="button" onClick={() => setShowShipDialog(true)}>
              {allowed.includes("ship") ? "Ship" : "Split Shipment"}
            </button>
          )}
          {isPlanner &&
            ["DRAFT", "CONFIRMED", "FULFILLING", "PARTIALLY_SHIPPED"].includes(order.status) && (
              <button type="button" onClick={() => setAddLineOpen(true)}>
                Add Line
              </button>
            )}
          {allowed.includes("cancel") && (
            <button type="button" onClick={() => setCancelOpen(true)}>
              Cancel Order
            </button>
          )}
          {showShipDialog && (
            <SplitShipmentDialog
              open={showShipDialog}
              orderId={order.id}
              onClose={() => setShowShipDialog(false)}
            />
          )}
        </div>
        {showShipDialog && (
          <SplitShipmentDialog
            open={showShipDialog}
            orderId={order.id}
            onClose={() => setShowShipDialog(false)}
          />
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

      {activeTimeline && (
        <div ref={timelineRef}>
          <SkuTimelinePanel skuId={activeTimeline.sku_id} locationIds={tlLocs} />
        </div>
      )}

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
          {showShipDialog && (
            <SplitShipmentDialog
              open={showShipDialog}
              orderId={order.id}
              onClose={() => setShowShipDialog(false)}
            />
          )}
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
    </div>
  );
}
