import type { OrderDetail, OrderLineDetail, OrderStatus } from "../../types/api";

export type OrderAction = "confirm" | "release" | "ship" | "split" | "cancel" | "edit";

export function getAllowedOrderActions(status: OrderStatus, isPlanner: boolean): OrderAction[] {
  if (!isPlanner) return [];
  switch (status) {
    case "DRAFT":
      return ["confirm", "edit", "cancel"];
    case "CONFIRMED":
      return ["release", "split", "edit", "cancel"];
    case "FULFILLING":
      return ["ship", "split", "edit", "cancel"];
    case "PARTIALLY_SHIPPED":
      return ["ship", "split", "cancel"];
    case "SHIPPED":
    case "CANCELED":
      return [];
  }
}

/** Mirror the backend order-line lifecycle, including partially shipped orders. */
export function canEditOrderLines(status: OrderStatus, isPlanner: boolean): boolean {
  return isPlanner && status !== "SHIPPED" && status !== "CANCELED";
}

export function getOutstandingUnits(line: OrderLineDetail): number {
  return line.canceled_at ? 0 : Math.max(0, line.requested_qty - line.shipped_qty);
}

export function getReadyToShipUnits(line: OrderLineDetail): number {
  return Math.min(
    getOutstandingUnits(line),
    line.allocations.reduce((sum, allocation) => {
      return sum + (allocation.source_type === "ON_HAND" ? allocation.qty : 0);
    }, 0),
  );
}

/** Keep eligibility and full-vs-partial selection identical in order and exception flows. */
export function getShipmentReadiness(order: OrderDetail): { shippable: number; canFill: boolean } {
  if (order.status === "CANCELED") return { shippable: 0, canFill: false };
  const outstanding = order.lines.reduce((total, line) => total + getOutstandingUnits(line), 0);
  const shippable = order.lines.reduce((total, line) => total + getReadyToShipUnits(line), 0);
  return { shippable, canFill: outstanding > 0 && shippable === outstanding };
}
