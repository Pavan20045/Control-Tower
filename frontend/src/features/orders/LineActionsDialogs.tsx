import { useState, type FormEvent } from "react";
import { Dialog } from "../../components/Dialog";
import { FormField } from "../../components/FormField";
import { useIdempotentKey } from "../../hooks/useIdempotentMutation";
import { parseApiError } from "../../utils/errors";
import { useGetLocationsQuery } from "../catalog/catalogApi";
import { useGetInventoryQuery } from "../supply/supplyApi";
import {
  useGetOrderQuery,
  useGetReassignPreviewQuery,
  useOverridePromisedDateMutation,
  useReassignLocationMutation,
} from "./ordersApi";
import styles from "./OrderForms.module.css";

export function ReassignDialog({
  open,
  orderId,
  orderVersion,
  lineId,
  onClose,
}: {
  open: boolean;
  orderId: number;
  orderVersion: number;
  lineId: number;
  onClose: () => void;
}) {
  const orderQuery = useGetOrderQuery(orderId, { skip: !open, refetchOnMountOrArgChange: true });
  const order = orderQuery.data;
  const line = order?.lines.find((l) => l.id === lineId);
  const { data: locations = [] } = useGetLocationsQuery();
  const { data: invRows = [] } = useGetInventoryQuery(line ? { sku_id: line.sku_id } : {}, {
    skip: !open || !line,
  });
  const [reassign, { isLoading }] = useReassignLocationMutation();
  const { getKey, renewKey } = useIdempotentKey();
  const [locationId, setLocationId] = useState("");
  const [reason, setReason] = useState("");
  const [errMsg, setErrMsg] = useState<string | null>(null);
  const [comparison, setComparison] = useState<Record<string, Record<string, unknown>> | null>(
    null,
  );

  const currentLocId = line?.plan?.planned_location_id ?? null;
  const activeVersion = order?.version ?? orderVersion;
  const selectedLocNum = locationId ? Number(locationId) : 0;
  const previewQuery = useGetReassignPreviewQuery(
    { orderId, lineId, locationId: selectedLocNum },
    {
      skip: !open || !selectedLocNum || selectedLocNum === currentLocId,
      refetchOnMountOrArgChange: true,
    },
  );
  const preview = previewQuery.data;

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setErrMsg(null);
    setComparison(null);
    if (!locationId || !reason.trim()) {
      setErrMsg("Select a location and enter a reason.");
      return;
    }
    if (currentLocId !== null && Number(locationId) === currentLocId) {
      setErrMsg("Select a different warehouse from the current fulfillment location.");
      return;
    }
    try {
      await reassign({
        order_id: orderId,
        order_version: activeVersion,
        line_id: lineId,
        location_id: Number(locationId),
        reason: reason.trim(),
        idempotencyKey: getKey(),
      }).unwrap();
      renewKey();
      onClose();
    } catch (err) {
      const parsed = parseApiError(err);
      if (parsed.status === 409) {
        orderQuery.refetch();
        setErrMsg(
          "The order has changed since you opened this dialog. The latest fulfillment information has been loaded. Please review the updated plan before continuing.",
        );
      } else {
        setErrMsg(parsed.message);
      }
      if (parsed.details && "current" in parsed.details && "proposed" in parsed.details) {
        setComparison(parsed.details as Record<string, Record<string, unknown>>);
      }
    }
  };

  return (
    <Dialog open={open} title="Reassign Location" onClose={onClose}>
      <form onSubmit={handleSubmit} className={styles.form}>
        {order && line && (
          <div
            style={{
              padding: "0.5rem",
              background: "var(--surface-subtle, #f8fafc)",
              borderRadius: 6,
              fontSize: "0.9rem",
            }}
          >
            <div>
              <strong>Order:</strong> {order.order_number} | <strong>Customer:</strong>{" "}
              {order.customer_name} | <strong>Priority:</strong> {order.priority}
            </div>
            <div>
              <strong>SKU:</strong> #{line.sku_id}
            </div>
            <div>
              <strong>Requested:</strong> {line.requested_qty} | <strong>Allocated:</strong>{" "}
              {line.plan?.allocated_qty ?? 0} | <strong>Backordered:</strong>{" "}
              {line.plan?.backordered_qty ?? 0}
            </div>
            <div>
              <strong>Current Location:</strong>{" "}
              {locations.find((l) => l.id === currentLocId)?.code ?? "Unassigned"} |{" "}
              <strong>Promised:</strong> {line.effective_promise ?? "Not yet determined"}
            </div>
          </div>
        )}
        {errMsg && (
          <p className={styles.serverError} role="alert">
            {errMsg}
          </p>
        )}
        {comparison && (
          <table style={{ width: "100%", borderCollapse: "collapse", fontSize: "0.85rem" }}>
            <thead>
              <tr>
                <th>Parameter</th>
                <th>Current Plan</th>
                <th>Proposed Plan</th>
              </tr>
            </thead>
            <tbody>
              <tr>
                <td>Allocated</td>
                <td>{String(comparison.current?.allocated_qty ?? "—")}</td>
                <td>{String(comparison.proposed?.allocated_qty ?? "—")}</td>
              </tr>
              <tr>
                <td>Backordered</td>
                <td>{String(comparison.current?.backordered_qty ?? "—")}</td>
                <td>{String(comparison.proposed?.backordered_qty ?? "—")}</td>
              </tr>
              <tr>
                <td>Promised Date</td>
                <td>{String(comparison.current?.promised_ship_date ?? "Not yet determined")}</td>
                <td>{String(comparison.proposed?.promised_ship_date ?? "Not yet determined")}</td>
              </tr>
            </tbody>
          </table>
        )}
        <FormField id="ra-loc" label="Alternative Warehouse">
          <select
            id="ra-loc"
            value={locationId}
            onChange={(e) => {
              setLocationId(e.target.value);
              renewKey();
            }}
          >
            <option value="">Select location</option>
            {locations.map((l) => {
              const inv = invRows.find((r) => r.location_id === l.id);
              const invLabel = inv ? ` (On-hand: ${inv.on_hand_qty})` : "";
              return (
                <option key={l.id} value={l.id} disabled={l.id === currentLocId}>
                  {l.code} — {l.name}
                  {invLabel}
                  {l.id === currentLocId ? " [Current]" : ""}
                </option>
              );
            })}
          </select>
        </FormField>
        {previewQuery.isFetching && <p>Loading warehouse availability & preview...</p>}
        {preview && !previewQuery.isFetching && (
          <table style={{ width: "100%", borderCollapse: "collapse", fontSize: "0.85rem" }}>
            <thead>
              <tr>
                <th>
                  Warehouse ({preview.location_code} — {preview.location_name})
                </th>
                <th>Value</th>
              </tr>
            </thead>
            <tbody>
              <tr>
                <td>Requested order quantity</td>
                <td>{preview.requested_qty}</td>
              </tr>
              <tr>
                <td>Physical on-hand</td>
                <td>{preview.physical_on_hand_qty}</td>
              </tr>
              <tr>
                <td>Reserved for other orders</td>
                <td>{preview.reserved_for_other_orders_qty}</td>
              </tr>
              <tr>
                <td>Unallocated on-hand</td>
                <td>{preview.unallocated_on_hand_qty}</td>
              </tr>
              <tr>
                <td>Incoming inventory</td>
                <td>{preview.incoming_qty}</td>
              </tr>
              {preview.receipts.length > 0 && (
                <tr>
                  <td>Inbound receipts</td>
                  <td>
                    {preview.receipts
                      .map((r) => `${r.receipt_code} (${r.quantity} on ${r.expected_arrival_date})`)
                      .join(", ")}
                  </td>
                </tr>
              )}
              <tr>
                <td>Immediate allocatable</td>
                <td>{preview.immediate_allocatable_qty}</td>
              </tr>
              <tr>
                <td>Inbound allocatable</td>
                <td>{preview.inbound_allocatable_qty}</td>
              </tr>
              <tr>
                <td>Projected total allocated</td>
                <td>{preview.projected_allocated_qty}</td>
              </tr>
              <tr>
                <td>Projected backordered</td>
                <td>{preview.projected_backordered_qty}</td>
              </tr>
              <tr>
                <td>Projected promised ship date</td>
                <td>{preview.projected_promised_ship_date ?? "Not yet determined"}</td>
              </tr>
            </tbody>
          </table>
        )}
        <FormField id="ra-reason" label="Reason">
          <input
            id="ra-reason"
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
            disabled={isLoading || previewQuery.isFetching || !previewQuery.isSuccess}
            className={styles.primaryBtn}
          >
            {isLoading ? "Reassigning..." : "Reassign"}
          </button>
        </div>
      </form>
    </Dialog>
  );
}

export function OverrideDateDialog({
  open,
  orderId,
  lineId,
  onClose,
}: {
  open: boolean;
  orderId: number;
  orderVersion?: number;
  lineId: number;
  onClose: () => void;
}) {
  const orderQuery = useGetOrderQuery(orderId, { skip: !open, refetchOnMountOrArgChange: true });
  const order = orderQuery.data;
  const line = order?.lines.find((l) => l.id === lineId);
  const [overrideDate, { isLoading }] = useOverridePromisedDateMutation();
  const { getKey, renewKey } = useIdempotentKey();
  const [dateVal, setDateVal] = useState("");
  const [reason, setReason] = useState("");
  const [errMsg, setErrMsg] = useState<string | null>(null);

  const calcDate = line?.plan?.promised_ship_date ?? null;
  const showShortageWarning = Boolean(dateVal) && (!calcDate || dateVal < calcDate);

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setErrMsg(null);
    if (!order) {
      setErrMsg("Order data is still loading.");
      return;
    }
    if (!reason.trim()) {
      setErrMsg("Enter a reason.");
      return;
    }
    try {
      await overrideDate({
        order_id: orderId,
        order_version: order.version,
        line_id: lineId,
        promised_date: dateVal || null,
        reason: reason.trim(),
        idempotencyKey: getKey(),
      }).unwrap();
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
    <Dialog open={open} title="Override Promised Date" onClose={onClose}>
      <form onSubmit={handleSubmit} className={styles.form}>
        {order && line && (
          <div
            style={{
              padding: "0.5rem",
              background: "var(--surface-subtle, #f8fafc)",
              borderRadius: 6,
              fontSize: "0.9rem",
            }}
          >
            <div>
              <strong>Order:</strong> {order.order_number} | <strong>Customer:</strong>{" "}
              {order.customer_name}
            </div>
            <div>
              <strong>SKU:</strong> #{line.sku_id} | <strong>Requested:</strong>{" "}
              {line.requested_qty} | <strong>Allocated:</strong> {line.plan?.allocated_qty ?? 0} |{" "}
              <strong>Backordered:</strong> {line.plan?.backordered_qty ?? 0}
            </div>
            <div>
              <strong>Requested Date:</strong> {order.requested_ship_date ?? "Not specified"} |{" "}
              <strong>Calculated Date:</strong> {calcDate ?? "Not yet determined"}
            </div>
            <div>
              <strong>Effective Date:</strong> {line.effective_promise ?? "Not yet determined"}
            </div>
          </div>
        )}
        {showShortageWarning && (
          <p
            role="alert"
            style={{ color: "var(--color-warning, #b45309)", fontSize: "0.85rem", margin: 0 }}
          >
            The selected promised date is not currently supported by the available fulfillment plan.
            This action records a manual commitment but does not resolve the underlying inventory
            shortage.
          </p>
        )}
        {errMsg && (
          <p className={styles.serverError} role="alert">
            {errMsg}
          </p>
        )}
        <FormField id="ov-date" label="Promised Date (leave empty to clear)">
          <input
            id="ov-date"
            type="date"
            value={dateVal}
            onChange={(e) => {
              setDateVal(e.target.value);
              renewKey();
            }}
          />
        </FormField>
        <FormField id="ov-reason" label="Reason">
          <input
            id="ov-reason"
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
            {isLoading ? "Saving..." : "Save Override"}
          </button>
        </div>
      </form>
    </Dialog>
  );
}
