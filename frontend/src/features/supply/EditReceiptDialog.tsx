import { useState, type FormEvent } from "react";
import { Dialog } from "../../components/Dialog";
import { FormField } from "../../components/FormField";
import type { Receipt } from "../../types/api";
import { parseApiError } from "../../utils/errors";
import { parseApiInstant, timeZoneLabel, toDateTimeInput } from "../../utils/format";
import styles from "../orders/OrderForms.module.css";
import { useUpdateReceiptMutation } from "./supplyApi";

import { convertEta } from "./receiptDateInput";
import { receiptProgress } from "./receiptProgress";

export function EditReceiptDialog({
  receipt,
  timeZone,
  onClose,
  onConflict,
}: {
  receipt: Receipt;
  timeZone: string;
  onClose: () => void;
  onConflict: () => void;
}) {
  const [updateReceipt, { isLoading }] = useUpdateReceiptMutation();
  const quantityLocked = receipt.purchase_order_id != null || receiptProgress(receipt).received > 0;
  const [qty, setQty] = useState(String(receipt.quantity));
  const originalWallTime = toDateTimeInput(receipt.expected_arrival_time, timeZone);
  const [eta, setEta] = useState(originalWallTime);
  const [reason, setReason] = useState("");
  const [errMsg, setErrMsg] = useState<string | null>(null);

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setErrMsg(null);
    if ((!quantityLocked && Number(qty) <= 0) || !eta || !reason.trim()) {
      setErrMsg("Quantity > 0, arrival time, and reason are required.");
      return;
    }
    const toUtc =
      eta === originalWallTime
        ? parseApiInstant(receipt.expected_arrival_time)?.toISOString()
        : convertEta(eta, timeZone, setErrMsg);
    if (!toUtc) return;
    try {
      await updateReceipt({
        id: receipt.id,
        body: {
          quantity: quantityLocked ? undefined : Number(qty),
          expected_arrival_time: toUtc,
          reason: reason.trim(),
          version: receipt.version,
        },
      }).unwrap();
      onClose();
    } catch (err) {
      const parsed = parseApiError(err);
      setErrMsg(parsed.message);
      if (parsed.status === 409) onConflict();
    }
  };

  return (
    <Dialog open title={`Edit ${receipt.receipt_code}`} onClose={onClose}>
      <form onSubmit={handleSubmit} className={styles.form} noValidate>
        {errMsg && (
          <p className={styles.serverError} role="alert">
            {errMsg}
          </p>
        )}
        <FormField id="er-qty" label="Quantity">
          <input
            id="er-qty"
            type="number"
            min={1}
            value={qty}
            readOnly={quantityLocked}
            onChange={(e) => setQty(e.target.value)}
          />
        </FormField>
        {quantityLocked && (
          <p>Quantity cannot be changed for a linked or partially received receipt.</p>
        )}
        <FormField id="er-eta" label={"Expected Arrival (" + timeZoneLabel(timeZone) + ")"}>
          <input
            id="er-eta"
            type="datetime-local"
            value={eta}
            onChange={(e) => setEta(e.target.value)}
          />
        </FormField>
        <FormField id="er-reason" label="Reason">
          <input
            id="er-reason"
            type="text"
            value={reason}
            onChange={(e) => setReason(e.target.value)}
          />
        </FormField>
        <div className={styles.actions}>
          <button type="button" onClick={onClose}>
            Cancel
          </button>
          <button type="submit" disabled={isLoading} className={styles.primaryBtn}>
            {isLoading ? "Saving..." : "Save Changes"}
          </button>
        </div>
      </form>
    </Dialog>
  );
}
