import { useState, type FormEvent } from "react";
import { Dialog } from "../../components/Dialog";
import { FormField } from "../../components/FormField";
import { useIdempotentKey } from "../../hooks/useIdempotentMutation";
import { parseApiError } from "../../utils/errors";
import styles from "./OrderForms.module.css";
import { useGetOrderQuery, useOverridePromisedDateMutation } from "./ordersApi";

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
