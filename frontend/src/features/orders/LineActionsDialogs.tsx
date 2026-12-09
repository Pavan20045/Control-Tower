import { useState, type FormEvent } from "react";
import { Dialog } from "../../components/Dialog";
import { FormField } from "../../components/FormField";
import { useIdempotentKey } from "../../hooks/useIdempotentMutation";
import { parseApiError } from "../../utils/errors";
import { useGetLocationsQuery } from "../catalog/catalogApi";
import { useOverridePromisedDateMutation, useReassignLocationMutation } from "./ordersApi";
import styles from "./OrderForms.module.css";

export function ReassignDialog({
  open,
  orderId,
  orderVersion,
  lineId,
  onClose,
}: {
  open: boolean;
  orderId: number;
  orderVersion: number;
  lineId: number;
  onClose: () => void;
}) {
  const { data: locations = [] } = useGetLocationsQuery();
  const [reassign, { isLoading }] = useReassignLocationMutation();
  const { getKey, renewKey } = useIdempotentKey();
  const [locationId, setLocationId] = useState("");
  const [reason, setReason] = useState("");
  const [errMsg, setErrMsg] = useState<string | null>(null);
  const [comparison, setComparison] = useState<Record<string, unknown> | null>(null);

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setErrMsg(null);
    setComparison(null);
    if (!locationId || !reason.trim()) {
      setErrMsg("Select a location and enter a reason.");
      return;
    }
    try {
      await reassign({
        order_id: orderId,
        order_version: orderVersion,
        line_id: lineId,
        location_id: Number(locationId),
        reason: reason.trim(),
        idempotencyKey: getKey(),
      }).unwrap();
      renewKey();
      onClose();
    } catch (err) {
      const parsed = parseApiError(err);
      setErrMsg(parsed.message);
      if (parsed.details) setComparison(parsed.details);
    }
  };

  return (
    <Dialog open={open} title="Reassign Location" onClose={onClose}>
      <form onSubmit={handleSubmit} className={styles.form}>
        {errMsg && (
          <p className={styles.serverError} role="alert">
            {errMsg}
          </p>
        )}
        {comparison && <pre>{JSON.stringify(comparison, null, 2)}</pre>}
        <FormField id="ra-loc" label="New Location">
          <select
            id="ra-loc"
            value={locationId}
            onChange={(e) => {
              setLocationId(e.target.value);
              renewKey();
            }}
          >
            <option value="">Select location</option>
            {locations.map((l) => (
              <option key={l.id} value={l.id}>
                {l.code} — {l.name}
              </option>
            ))}
          </select>
        </FormField>
        <FormField id="ra-reason" label="Reason">
          <input
            id="ra-reason"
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
            {isLoading ? "Reassigning..." : "Reassign"}
          </button>
        </div>
      </form>
    </Dialog>
  );
}

export function OverrideDateDialog({
  open,
  orderId,
  orderVersion,
  lineId,
  onClose,
}: {
  open: boolean;
  orderId: number;
  orderVersion: number;
  lineId: number;
  onClose: () => void;
}) {
  const [overrideDate, { isLoading }] = useOverridePromisedDateMutation();
  const { getKey, renewKey } = useIdempotentKey();
  const [dateVal, setDateVal] = useState("");
  const [reason, setReason] = useState("");
  const [errMsg, setErrMsg] = useState<string | null>(null);

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setErrMsg(null);
    if (!reason.trim()) {
      setErrMsg("Enter a reason.");
      return;
    }
    try {
      await overrideDate({
        order_id: orderId,
        order_version: orderVersion,
        line_id: lineId,
        promised_date: dateVal || null,
        reason: reason.trim(),
        idempotencyKey: getKey(),
      }).unwrap();
      renewKey();
      onClose();
    } catch (err) {
      setErrMsg(parseApiError(err).message);
    }
  };

  return (
    <Dialog open={open} title="Override Promised Date" onClose={onClose}>
      <form onSubmit={handleSubmit} className={styles.form}>
        {errMsg && (
          <p className={styles.serverError} role="alert">
            {errMsg}
          </p>
        )}
        <FormField id="ov-date" label="Promised Date (leave empty to clear)">
          <input
            id="ov-date"
            type="date"
            value={dateVal}
            onChange={(e) => {
              setDateVal(e.target.value);
              renewKey();
            }}
          />
        </FormField>
        <FormField id="ov-reason" label="Reason">
          <input
            id="ov-reason"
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
            {isLoading ? "Saving..." : "Save Override"}
          </button>
        </div>
      </form>
    </Dialog>
  );
}
