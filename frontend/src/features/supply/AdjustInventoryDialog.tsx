import { useState, type FormEvent } from "react";
import { Dialog } from "../../components/Dialog";
import { FormField } from "../../components/FormField";
import { useIdempotentKey } from "../../hooks/useIdempotentMutation";
import type { InventoryBalance, Location, Sku } from "../../types/api";
import { parseApiError } from "../../utils/errors";
import { useGetLocationsQuery, useGetSkusQuery } from "../catalog/catalogApi";
import styles from "../orders/OrderForms.module.css";
import { useAdjustInventoryMutation } from "./supplyApi";

interface AdjustInventoryDialogProps {
  open: boolean;
  initialBalance: InventoryBalance | null;
  onClose: () => void;
  onConflict: () => void;
}

export function AdjustInventoryDialog({
  open,
  initialBalance,
  onClose,
  onConflict,
}: AdjustInventoryDialogProps) {
  const { data: skus = [] } = useGetSkusQuery();
  const { data: locations = [] } = useGetLocationsQuery();
  const [adjustInventory, { isLoading }] = useAdjustInventoryMutation();
  const { getKey, renewKey } = useIdempotentKey();

  const [skuId, setSkuId] = useState(initialBalance ? String(initialBalance.sku_id) : "");
  const [locId, setLocId] = useState(initialBalance ? String(initialBalance.location_id) : "");
  const [delta, setDelta] = useState("");
  const [reason, setReason] = useState("");
  const [errMsg, setErrMsg] = useState<string | null>(null);

  const currentQty = initialBalance?.on_hand_qty ?? 0;
  const version = initialBalance?.version ?? 0;

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setErrMsg(null);
    const deltaNum = Number(delta);
    if (!skuId || !locId) {
      setErrMsg("Select a SKU and location.");
      return;
    }
    if (!Number.isInteger(deltaNum) || deltaNum === 0) {
      setErrMsg("Enter a non-zero integer quantity adjustment.");
      return;
    }
    if (currentQty + deltaNum < 0) {
      setErrMsg("Adjustment cannot make on-hand inventory negative.");
      return;
    }
    if (!reason.trim()) {
      setErrMsg("Enter a reason for this adjustment.");
      return;
    }

    try {
      await adjustInventory({
        body: {
          sku_id: Number(skuId),
          location_id: Number(locId),
          delta_qty: deltaNum,
          reason: reason.trim(),
          version,
        },
        idempotencyKey: getKey(),
      }).unwrap();
      renewKey();
      onClose();
    } catch (err) {
      const parsed = parseApiError(err);
      setErrMsg(parsed.message);
      if (parsed.status === 409) onConflict();
    }
  };

  return (
    <Dialog open={open} title="Adjust Inventory" onClose={onClose}>
      <form onSubmit={handleSubmit} className={styles.form} noValidate>
        {errMsg && (
          <p className={styles.serverError} role="alert">
            {errMsg}
          </p>
        )}
        {!initialBalance && (
          <div className={styles.row}>
            <FormField id="adj-sku" label="SKU">
              <select
                id="adj-sku"
                value={skuId}
                onChange={(e) => {
                  setSkuId(e.target.value);
                  renewKey();
                }}
              >
                <option value="">Select SKU</option>
                {skus.map((s: Sku) => (
                  <option key={s.id} value={s.id}>
                    {s.sku_code} — {s.name}
                  </option>
                ))}
              </select>
            </FormField>
            <FormField id="adj-loc" label="Location">
              <select
                id="adj-loc"
                value={locId}
                onChange={(e) => {
                  setLocId(e.target.value);
                  renewKey();
                }}
              >
                <option value="">Select Location</option>
                {locations.map((l: Location) => (
                  <option key={l.id} value={l.id}>
                    {l.code} — {l.name}
                  </option>
                ))}
              </select>
            </FormField>
          </div>
        )}
        <FormField id="adj-delta" label="Quantity Delta (+/-)">
          <input
            id="adj-delta"
            type="number"
            value={delta}
            onChange={(e) => {
              setDelta(e.target.value);
              renewKey();
            }}
          />
        </FormField>
        <FormField id="adj-reason" label="Reason">
          <input
            id="adj-reason"
            type="text"
            value={reason}
            onChange={(e) => {
              setReason(e.target.value);
              renewKey();
            }}
          />
        </FormField>
        <div className={styles.actions}>
          <button type="button" onClick={onClose}>
            Cancel
          </button>
          <button type="submit" disabled={isLoading} className={styles.primaryBtn}>
            {isLoading ? "Saving..." : "Apply Adjustment"}
          </button>
        </div>
      </form>
    </Dialog>
  );
}
