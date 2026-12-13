import { BASE_COLORS } from "./chartUtils";
export const historySeries = [
  { key: "shipped_qty", label: "Shipped", color: BASE_COLORS[0] },
  { key: "inventory_in", label: "Inventory in", color: BASE_COLORS[2] },
  { key: "inventory_out", label: "Inventory out", color: BASE_COLORS[3] },
] as const;
