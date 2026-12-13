import { useState, type FormEvent } from "react";
import { Dialog } from "../../components/Dialog";
import { FormField } from "../../components/FormField";
import type { OrderLineDetail } from "../../types/api";
import { parseApiError } from "../../utils/errors";
import { useGetLocationsQuery } from "../catalog/catalogApi";
import styles from "./OrderForms.module.css";
import { useUpdateOrderLineMutation } from "./ordersApi";

export function EditOrderLineDialog({
  open,
  orderId,
  orderVersion,
  line,
  onClose,
}: {
  open: boolean;
  orderId: number;
  orderVersion: number;
  line: OrderLineDetail;
  onClose: () => void;
}) {
  const { data: locations = [] } = useGetLocationsQuery();
  const [updateLine, { isLoading }] = useUpdateOrderLineMutation();
  const [qty, setQty] = useState(String(line.requested_qty));
  const [locId, setLocId] = useState(
    line.preferred_location_id ? String(line.preferred_location_id) : "",
  );
  const [errMsg, setErrMsg] = useState<string | null>(null);

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setErrMsg(null);
    const qNum = Number(qty);
    if (!Number.isInteger(qNum) || qNum < line.shipped_qty || qNum <= 0) {
      setErrMsg(`Quantity must be at least ${Math.max(1, line.shipped_qty)}.`);
      return;
    }
    try {
      await updateLine({
        orderId,
        lineId: line.id,
        body: {
          version: orderVersion,
          requested_qty: qNum,
        },
      }).unwrap();
      onClose();
    } catch (err) {
      const parsed = parseApiError(err);
      setErrMsg(
        parsed.status === 409
          ? "This record has changed since you opened the dialog. Review the updated information before continuing."
          : parsed.message,
      );
    }
  };

  return (
    <Dialog open={open} title="Edit Order Line" onClose={onClose}>
      <form onSubmit={handleSubmit} className={styles.form}>
        {errMsg && (
          <p className={styles.serverError} role="alert">
            {errMsg}
          </p>
        )}
        <FormField id="edit-qty" label="Requested Quantity">
          <input
            id="edit-qty"
            type="number"
            min={Math.max(1, line.shipped_qty)}
            value={qty}
            onChange={(e) => setQty(e.target.value)}
          />
        </FormField>
        <FormField id="edit-loc" label="Preferred Location (optional)">
          <select id="edit-loc" value={locId} onChange={(e) => setLocId(e.target.value)}>
            <option value="">Auto-select</option>
            {locations.map((l) => (
              <option key={l.id} value={l.id}>
                {l.code} — {l.name}
              </option>
            ))}
          </select>
        </FormField>
        <div className={styles.actions}>
          <button type="button" onClick={onClose}>
            Cancel
          </button>
          <button type="submit" disabled={isLoading} className={styles.primaryBtn}>
            {isLoading ? "Saving..." : "Save Line"}
          </button>
        </div>
      </form>
    </Dialog>
  );
}
