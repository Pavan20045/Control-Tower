import { useState, type FormEvent } from "react";
import { Dialog } from "../../components/Dialog";
import { FormField } from "../../components/FormField";
import { useIdempotentKey } from "../../hooks/useIdempotentMutation";
import type { Location, Receipt, Sku } from "../../types/api";
import { parseApiError } from "../../utils/errors";
import {
  fromDateTimeInput,
  parseApiInstant,
  resolveTimeZone,
  timeZoneLabel,
  toDateTimeInput,
} from "../../utils/format";
import { useGetLocationsQuery, useGetSkusQuery } from "../catalog/catalogApi";
import styles from "../orders/OrderForms.module.css";
import { useCreateReceiptMutation, useUpdateReceiptMutation } from "./supplyApi";

function convertEta(
  value: string,
  timeZone: string,
  setError: (message: string) => void,
): string | null {
  try {
    return fromDateTimeInput(value, timeZone);
  } catch (err) {
    setError(err instanceof Error ? err.message : "Enter a valid arrival time.");
    return null;
  }
}

export function CreateReceiptDialog({ open, onClose }: { open: boolean; onClose: () => void }) {
  const { data: skus = [] } = useGetSkusQuery();
  const { data: locations = [] } = useGetLocationsQuery();
  const [createReceipt, { isLoading }] = useCreateReceiptMutation();
  const { getKey, renewKey } = useIdempotentKey();

  const [code, setCode] = useState("");
  const [skuId, setSkuId] = useState("");
  const [locId, setLocId] = useState("");
  const [qty, setQty] = useState("1");
  const [eta, setEta] = useState("");
  const timeZone = resolveTimeZone(locations.find((l) => l.id === Number(locId))?.timezone);
  const [errMsg, setErrMsg] = useState<string | null>(null);

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setErrMsg(null);
    if (!code.trim() || !skuId || !locId || Number(qty) <= 0 || !eta) {
      setErrMsg("All fields are required and quantity must be > 0.");
      return;
    }
    const toUtc = convertEta(eta, timeZone, setErrMsg);
    if (!toUtc) return;
    try {
      await createReceipt({
        body: {
          receipt_code: code.trim(),
          sku_id: Number(skuId),
          location_id: Number(locId),
          quantity: Number(qty),
          expected_arrival_time: toUtc,
        },
        idempotencyKey: getKey(),
      }).unwrap();
      renewKey();
      onClose();
    } catch (err) {
      setErrMsg(parseApiError(err).message);
    }
  };

  return (
    <Dialog open={open} title="Create Inbound Receipt" onClose={onClose}>
      <form onSubmit={handleSubmit} className={styles.form} noValidate>
        {errMsg && (
          <p className={styles.serverError} role="alert">
            {errMsg}
          </p>
        )}
        <FormField id="cr-code" label="Receipt Code">
          <input
            id="cr-code"
            type="text"
            value={code}
            onChange={(e) => {
              setCode(e.target.value);
              renewKey();
            }}
          />
        </FormField>
        <div className={styles.row}>
          <FormField id="cr-sku" label="SKU">
            <select
              id="cr-sku"
              value={skuId}
              onChange={(e) => {
                setSkuId(e.target.value);
                renewKey();
              }}
            >
              <option value="">Select SKU</option>
              {skus.map((s: Sku) => (
                <option key={s.id} value={s.id}>
                  {s.sku_code}
                </option>
              ))}
            </select>
          </FormField>
          <FormField id="cr-loc" label="Location">
            <select
              id="cr-loc"
              value={locId}
              onChange={(e) => {
                setLocId(e.target.value);
                renewKey();
              }}
            >
              <option value="">Select Location</option>
              {locations.map((l: Location) => (
                <option key={l.id} value={l.id}>
                  {l.code}
                </option>
              ))}
            </select>
          </FormField>
        </div>
        <div className={styles.row}>
          <FormField id="cr-qty" label="Quantity">
            <input
              id="cr-qty"
              type="number"
              min={1}
              value={qty}
              onChange={(e) => {
                setQty(e.target.value);
                renewKey();
              }}
            />
          </FormField>
          <FormField id="cr-eta" label={"Expected Arrival (" + timeZoneLabel(timeZone) + ")"}>
            <input
              id="cr-eta"
              type="datetime-local"
              value={eta}
              onChange={(e) => {
                setEta(e.target.value);
                renewKey();
              }}
            />
          </FormField>
        </div>
        <div className={styles.actions}>
          <button type="button" onClick={onClose}>
            Cancel
          </button>
          <button type="submit" disabled={isLoading} className={styles.primaryBtn}>
            {isLoading ? "Creating..." : "Create Receipt"}
          </button>
        </div>
      </form>
    </Dialog>
  );
}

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
  const [qty, setQty] = useState(String(receipt.quantity));
  const originalWallTime = toDateTimeInput(receipt.expected_arrival_time, timeZone);
  const [eta, setEta] = useState(originalWallTime);
  const [reason, setReason] = useState("");
  const [errMsg, setErrMsg] = useState<string | null>(null);

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setErrMsg(null);
    if (Number(qty) <= 0 || !eta || !reason.trim()) {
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
          quantity: Number(qty),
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
            onChange={(e) => setQty(e.target.value)}
          />
        </FormField>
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
