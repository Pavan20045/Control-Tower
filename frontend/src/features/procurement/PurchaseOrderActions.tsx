import type { PurchaseOrder } from "./procurementApi";
import styles from "./PurchaseOrderLines.module.css";

export type PurchaseOrderAction = "approve" | "order" | "confirm" | "cancel";

interface Props {
  order: PurchaseOrder;
  disabled: boolean;
  onAction: (order: PurchaseOrder, action: PurchaseOrderAction) => void;
}

export function PurchaseOrderActions({ order, disabled, onAction }: Props) {
  const canConfirm = order.status === "APPROVED" || order.status === "ORDERED";
  const canCancel = order.status !== "RECEIVED" && order.status !== "CANCELED";
  return (
    <div className={styles.actions}>
      {order.status === "DRAFT" && (
        <button type="button" disabled={disabled} onClick={() => onAction(order, "approve")}>
          Approve
        </button>
      )}
      {order.status === "APPROVED" && (
        <button type="button" disabled={disabled} onClick={() => onAction(order, "order")}>
          Place Order
        </button>
      )}
      {canConfirm && (
        <button type="button" disabled={disabled} onClick={() => onAction(order, "confirm")}>
          Confirm Supplier
        </button>
      )}
      {canCancel && (
        <button type="button" disabled={disabled} onClick={() => onAction(order, "cancel")}>
          Cancel
        </button>
      )}
    </div>
  );
}
