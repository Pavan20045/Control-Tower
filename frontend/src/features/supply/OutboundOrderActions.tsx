import { Link } from "react-router-dom";
import { orderDetailPath } from "../orders/orderPaths";
import { getAllowedOrderActions } from "../orders/orderSelectors";
import type { OutboundOrder } from "./outboundApi";
import styles from "./OutboundTab.module.css";

export type ShipmentDialogSelection = { id: number; mode: "ship" | "split" };
export type OutboundActions = {
  isPlanner: boolean;
  releasing: boolean;
  releaseOrder: (order: OutboundOrder) => void;
  setShipment: (order: ShipmentDialogSelection) => void;
  showHistory: (order: OutboundOrder) => void;
};

export function OutboundOrderActions({
  order: o,
  actions: { isPlanner, releasing, releaseOrder, setShipment, showHistory },
}: {
  order: OutboundOrder;
  actions: OutboundActions;
}) {
  const allowed = getAllowedOrderActions(o.status, isPlanner);
  return (
    <div className={styles.actions}>
      <Link to={orderDetailPath(o.order_number)}>View Order</Link>
      {allowed.includes("release") && (
        <button type="button" disabled={releasing} onClick={() => releaseOrder(o)}>
          Release for Fulfillment
        </button>
      )}
      {o.ready_qty > 0 && allowed.includes("ship") && o.readiness === "READY_FULL" && (
        <button type="button" onClick={() => setShipment({ id: o.id, mode: "ship" })}>
          Full Shipment
        </button>
      )}
      {o.ready_qty > 0 && allowed.includes("split") && o.readiness === "READY_PARTIAL" && (
        <button type="button" onClick={() => setShipment({ id: o.id, mode: "split" })}>
          Partial Shipment
        </button>
      )}
      {o.shipped_qty > 0 && (
        <button type="button" onClick={() => showHistory(o)}>
          View Shipment History
        </button>
      )}
    </div>
  );
}
