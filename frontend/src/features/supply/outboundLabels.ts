import type { DispatchReadiness, ShipmentProgress } from "./outboundApi";

export const READINESS: Record<DispatchReadiness, string> = {
  READY_FULL: "Fully Ready",
  READY_PARTIAL: "Partially Ready",
  WAITING_FOR_STOCK: "Awaiting Supply",
};

export const PROGRESS: Record<ShipmentProgress, string> = {
  NOT_SHIPPED: "Not Shipped",
  PARTIALLY_SHIPPED: "Partially Shipped",
  SHIPPED: "Fully Shipped",
};

export const filterOptions = <T extends string>(empty: string, options: Record<T, string>) => [
  { value: "", label: empty },
  ...Object.entries(options).map(([value, label]) => ({ value, label: String(label) })),
];
