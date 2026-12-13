import {
  getOutstandingUnits,
  getReadyToShipUnits,
  getShipmentReadiness,
} from "../orders/orderSelectors";
import { useState, type FormEvent } from "react";
import { Dialog } from "../../components/Dialog";
import { FormField } from "../../components/FormField";
import { ViewState } from "../../components/ViewState";
import { ExceptionSummaryContent } from "./ExceptionSummaryContent";
import { useIdempotentKey } from "../../hooks/useIdempotentMutation";
import type { ExceptionSummary, StructuredRecommendation } from "../../types/api";
import { parseApiError } from "../../utils/errors";
import {
  formatDateTime,
  fromDateTimeInput,
  resolveTimeZone,
  timeZoneLabel,
} from "../../utils/format";
import { useGetLocationsQuery } from "../catalog/catalogApi";
import {
  useGetOrderQuery,
  useShipOrderMutation,
  useSplitShipmentMutation,
} from "../orders/ordersApi";
import styles from "../orders/OrderForms.module.css";
import { useGetReceiptsQuery } from "../supply/supplyApi";
import { useExpediteReceiptMutation } from "./exceptionsApi";

export function ExpediteReceiptDialog({
  open,
  orderId,
  lineId,
  onClose,
}: {
  open: boolean;
  orderId: number;
  lineId: number;
  onClose: () => void;
}) {
  const { data: order } = useGetOrderQuery(orderId);
  const { data: receipts = [] } = useGetReceiptsQuery({});
  const { data: locations = [] } = useGetLocationsQuery();
  const [expedite, { isLoading }] = useExpediteReceiptMutation();
  const { getKey, renewKey } = useIdempotentKey();

  const line = order?.lines.find((l) => l.id === lineId);
  const receiptIds = new Set(
    (line?.allocations ?? []).map((a) => a.receipt_id).filter((x): x is number => x !== null),
  );
  const lineReceipts = receipts.filter((r) => receiptIds.has(r.id));

  const [receiptId, setReceiptId] = useState("");
  const [newEta, setNewEta] = useState("");
  const [reason, setReason] = useState("");
  const [errMsg, setErrMsg] = useState<string | null>(null);

  const selected = lineReceipts.find((r) => r.id === Number(receiptId));
  const zoneFor = (id: number | undefined) =>
    resolveTimeZone(locations.find((l) => l.id === id)?.timezone);
  const timeZone = zoneFor(selected?.location_id);

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setErrMsg(null);
    if (!selected || !newEta || !reason.trim()) {
      setErrMsg("Select a receipt, new earlier arrival time, and reason.");
      return;
    }
    let expectedArrival: string;
    try {
      expectedArrival = fromDateTimeInput(newEta, timeZone);
    } catch (err) {
      setErrMsg(err instanceof Error ? err.message : "Enter a valid arrival time.");
      return;
    }
    try {
      await expedite({
        receipt_id: selected.id,
        receipt_version: selected.version,
        new_expected_arrival_time: expectedArrival,
        reason: reason.trim(),
        idempotencyKey: getKey(),
      }).unwrap();
      renewKey();
      onClose();
    } catch (err) {
      setErrMsg(parseApiError(err).message);
    }
  };

  return (
    <Dialog open={open} title="Expedite Receipt" onClose={onClose}>
      <form onSubmit={handleSubmit} className={styles.form}>
        {errMsg && (
          <p className={styles.serverError} role="alert">
            {errMsg}
          </p>
        )}
        <FormField id="exp-rec" label="Allocated Receipt">
          <select
            id="exp-rec"
            value={receiptId}
            onChange={(e) => {
              setReceiptId(e.target.value);
              renewKey();
            }}
          >
            <option value="">Select receipt</option>
            {lineReceipts.map((r) => (
              <option key={r.id} value={r.id}>
                {r.receipt_code} (ETA:{" "}
                {formatDateTime(r.expected_arrival_time, zoneFor(r.location_id))})
              </option>
            ))}
          </select>
        </FormField>
        <FormField id="exp-eta" label={"New Earlier Arrival (" + timeZoneLabel(timeZone) + ")"}>
          <input
            id="exp-eta"
            type="datetime-local"
            value={newEta}
            onChange={(e) => {
              setNewEta(e.target.value);
              renewKey();
            }}
          />
        </FormField>
        <FormField id="exp-reason" label="Reason">
          <input
            id="exp-reason"
            type="text"
            value={reason}
            onChange={(e) => {
              setReason(e.target.value);
              renewKey();
            }}
          />
        </FormField>
        <div className={styles.actions}>
          <button type="button" onClick={onClose}>
            Cancel
          </button>
          <button type="submit" disabled={isLoading} className={styles.primaryBtn}>
            {isLoading ? "Expediting..." : "Expedite"}
          </button>
        </div>
      </form>
    </Dialog>
  );
}

export function SplitShipmentDialog({
  open,
  orderId,
  mode = "split",
  onClose,
}: {
  open: boolean;
  orderId: number;
  mode?: "ship" | "split";
  onClose: () => void;
}) {
  const orderQuery = useGetOrderQuery(orderId, { skip: !open, refetchOnMountOrArgChange: true });
  const order = orderQuery.data;
  const [split, { isLoading: isSplitting }] = useSplitShipmentMutation();
  const [shipOrder, { isLoading: isShipping }] = useShipOrderMutation();
  const isLoading = isSplitting || isShipping;
  const { getKey, renewKey } = useIdempotentKey();
  const [reason, setReason] = useState("");
  const [errMsg, setErrMsg] = useState<string | null>(null);

  const readiness = order ? getShipmentReadiness(order) : null;
  const shippableTotal = readiness?.shippable ?? 0;
  const effectiveMode = mode === "ship" && readiness && !readiness.canFill ? "split" : mode;

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setErrMsg(null);
    if (!order || shippableTotal <= 0) return;
    if (effectiveMode === "split" && !reason.trim()) {
      setErrMsg("Enter a reason.");
      return;
    }
    try {
      if (effectiveMode === "ship") {
        await shipOrder({
          id: order.id,
          version: order.version,
          idempotencyKey: getKey(),
        }).unwrap();
      } else {
        await split({
          order_id: order.id,
          order_version: order.version,
          reason: reason.trim(),
          idempotencyKey: getKey(),
        }).unwrap();
      }
      renewKey();
      onClose();
    } catch (err) {
      const parsed = parseApiError(err);
      if (parsed.status === 409) {
        orderQuery.refetch();
        setErrMsg(
          "This record has changed since you opened the dialog. Review the updated information before continuing.",
        );
      } else {
        setErrMsg(parsed.message);
      }
    }
  };

  return (
    <Dialog
      open={open}
      title={effectiveMode === "ship" ? "Ship Order" : "Split Shipment"}
      onClose={onClose}
    >
      <form onSubmit={handleSubmit} className={styles.form}>
        {order && (
          <div style={{ fontSize: "0.85rem" }}>
            <p style={{ margin: "0 0 0.5rem" }}>
              <strong>Order:</strong> {order.order_number} | <strong>Customer:</strong>{" "}
              {order.customer_name} | <strong>Status:</strong> {order.status}
            </p>
            <table style={{ width: "100%", borderCollapse: "collapse", marginBottom: "0.5rem" }}>
              <thead>
                <tr>
                  <th>SKU</th>
                  <th>Ordered</th>
                  <th>Shipped</th>
                  <th>Outstanding</th>
                  <th>On-Hand</th>
                  <th>Inbound</th>
                  <th>BO</th>
                  <th>Ship Now</th>
                </tr>
              </thead>
              <tbody>
                {order.lines.map((ln) => {
                  const oh = ln.allocations
                    .filter((a) => a.source_type === "ON_HAND")
                    .reduce((s, a) => s + a.qty, 0);
                  const inb = ln.allocations
                    .filter((a) => a.source_type === "RECEIPT")
                    .reduce((s, a) => s + a.qty, 0);
                  return (
                    <tr key={ln.id}>
                      <td>#{ln.sku_id}</td>
                      <td>{ln.requested_qty}</td>
                      <td>{ln.shipped_qty}</td>
                      <td>{getOutstandingUnits(ln)}</td>
                      <td>{oh}</td>
                      <td>{inb}</td>
                      <td>{ln.plan?.backordered_qty ?? 0}</td>
                      <td>
                        <strong>{getReadyToShipUnits(ln)}</strong>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
            <p style={{ margin: "0 0 0.5rem", color: "var(--color-warning, #b45309)" }}>
              Confirming this action will record the shipment of the displayed quantities, reduce
              physical inventory and update the order status.
            </p>
          </div>
        )}
        {errMsg && (
          <p className={styles.serverError} role="alert">
            {errMsg}
          </p>
        )}
        <FormField id="spl-reason" label="Reason">
          <input
            id="spl-reason"
            type="text"
            value={reason}
            onChange={(e) => {
              setReason(e.target.value);
              renewKey();
            }}
          />
        </FormField>
        <div className={styles.actions}>
          <button type="button" onClick={onClose}>
            Cancel
          </button>
          <button
            type="submit"
            disabled={isLoading || !order || shippableTotal <= 0}
            className={styles.primaryBtn}
          >
            {isLoading ? "Shipping..." : "Confirm and Ship"}
          </button>
        </div>
      </form>
    </Dialog>
  );
}

export function ExplainExceptionDialog({
  open,
  summary,
  isLoading,
  error,
  isPlanner = false,
  onSelectAction,
  onRetry,
  onClose,
}: {
  open: boolean;
  summary: ExceptionSummary | null;
  isLoading: boolean;
  error: string | null;
  isPlanner?: boolean;
  onSelectAction?: (rec: StructuredRecommendation) => void;
  onRetry?: () => void;
  onClose: () => void;
}) {
  return (
    <Dialog open={open} title="Exception Summary (Advisory only)" onClose={onClose}>
      {isLoading && <ViewState state={{ status: "loading", label: "Generating summary..." }} />}
      {error && (
        <div>
          <p className={styles.serverError} role="alert">
            {error}
          </p>
          {onRetry && (
            <button type="button" onClick={onRetry} disabled={isLoading}>
              Retry
            </button>
          )}
        </div>
      )}
      {summary && (
        <ExceptionSummaryContent
          summary={summary}
          isPlanner={isPlanner}
          onSelectAction={onSelectAction}
        />
      )}
    </Dialog>
  );
}
