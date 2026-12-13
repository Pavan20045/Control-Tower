import { receiptProgress } from "./receiptProgress";
import type { Receipt } from "../../types/api";

type Props = {
  receipt: Receipt;
  shipping: boolean;
  onEdit: () => void;
  onShip: () => void;
  onReceive: () => void;
  onCancel: () => void;
};

export function ReceiptRowActions({
  receipt,
  shipping,
  onEdit,
  onShip,
  onReceive,
  onCancel,
}: Props) {
  const { remaining } = receiptProgress(receipt);
  const linked = receipt.purchase_order_id != null;
  const active = receipt.status === "PLANNED" || receipt.status === "IN_TRANSIT";
  return (
    <div style={{ display: "flex", gap: "0.4rem", flexWrap: "wrap" }}>
      <button type="button" disabled={!active} onClick={onEdit}>
        Edit
      </button>
      <button type="button" disabled={receipt.status !== "PLANNED" || shipping} onClick={onShip}>
        Mark In Transit
      </button>
      <button type="button" disabled={!active || remaining === 0} onClick={onReceive}>
        Receive
      </button>
      <button type="button" disabled={!active || linked} onClick={onCancel}>
        Cancel
      </button>
    </div>
  );
}
