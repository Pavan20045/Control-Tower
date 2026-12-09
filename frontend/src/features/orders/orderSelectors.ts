import type { OrderStatus } from "../../types/api";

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
