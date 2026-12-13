import { useState, type FormEvent } from "react";
import { Dialog } from "../../components/Dialog";
import { FormField } from "../../components/FormField";
import { useIdempotentKey } from "../../hooks/useIdempotentMutation";
import { parseApiError } from "../../utils/errors";
import styles from "../orders/OrderForms.module.css";
import {
  useGetOrderQuery,
  useShipOrderMutation,
  useSplitShipmentMutation,
} from "../orders/ordersApi";
import {
  getOutstandingUnits,
  getReadyToShipUnits,
  getShipmentReadiness,
} from "../orders/orderSelectors";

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
