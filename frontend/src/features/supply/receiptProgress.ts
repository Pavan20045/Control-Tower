import type { Receipt } from "../../types/api";

export function receiptProgress(receipt: Receipt): { received: number; remaining: number } {
  const received = receipt.received_qty ?? (receipt.status === "RECEIVED" ? receipt.quantity : 0);
  const remaining =
    receipt.remaining_qty ??
    (receipt.status === "CANCELED" ? 0 : Math.max(0, receipt.quantity - received));
  return { received, remaining };
}
