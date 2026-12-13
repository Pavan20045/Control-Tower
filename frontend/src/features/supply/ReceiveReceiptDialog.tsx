import { useRef, useState, type FormEvent } from "react";
import { Dialog } from "../../components/Dialog";
import { FormField } from "../../components/FormField";
import { useIdempotentKey } from "../../hooks/useIdempotentMutation";
import type { Receipt } from "../../types/api";
import { parseApiError } from "../../utils/errors";
import { receiptProgress } from "./receiptProgress";
import { useReceiveReceiptMutation } from "./supplyApi";

interface Props {
  receipt: Receipt;
  onClose: () => void;
  onConflict: (message: string) => void;
}

export function ReceiveReceiptDialog({ receipt, onClose, onConflict }: Props) {
  const { received, remaining } = receiptProgress(receipt);
  const [quantityText, setQuantity] = useState(String(remaining));
  const [error, setError] = useState("");
  const [receive, { isLoading }] = useReceiveReceiptMutation();
  const gate = useRef(false);
  const { getKey, renewKey } = useIdempotentKey();
  const close = () => {
    if (!gate.current) onClose();
  };

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (gate.current) return;
    const quantity = Number(quantityText);
    if (!Number.isSafeInteger(quantity) || quantity < 1 || quantity > remaining) {
      setError(`Enter a whole number from 1 to ${remaining}.`);
      return;
    }
    setError("");
    gate.current = true;
    try {
      await receive({
        id: receipt.id,
        quantity,
        version: receipt.version,
        idempotencyKey: getKey(),
      }).unwrap();
      onClose();
    } catch (error) {
      const parsed = parseApiError(error);
      if (parsed.status === 409) onConflict(parsed.message);
      else setError(parsed.message);
    } finally {
      gate.current = false;
    }
  }

  return (
    <Dialog open title="Confirm Receive" onClose={close}>
      <form onSubmit={submit}>
        <p>
          {receipt.receipt_code}: {received} received, {remaining} remaining. Only this quantity
          will be added to on-hand inventory.
        </p>
        <FormField id="receipt-receive-quantity" label="Quantity to Receive">
          <input
            id="receipt-receive-quantity"
            inputMode="numeric"
            value={quantityText}
            disabled={isLoading}
            onChange={(event) => {
              setQuantity(event.target.value);
              renewKey();
            }}
          />
        </FormField>
        {error && <p role="alert">{error}</p>}
        <div style={{ display: "flex", gap: "0.5rem", justifyContent: "flex-end" }}>
          <button type="button" onClick={close} disabled={isLoading}>
            Back
          </button>
          <button type="submit" disabled={isLoading || remaining === 0}>
            {isLoading ? "Receiving..." : "Confirm Receive"}
          </button>
        </div>
      </form>
    </Dialog>
  );
}
