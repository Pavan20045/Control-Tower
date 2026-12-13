import { useState, type FormEvent } from "react";
import { Dialog } from "../../components/Dialog";
import { FormField } from "../../components/FormField";
import { useIdempotentKey } from "../../hooks/useIdempotentMutation";
import { parseApiError } from "../../utils/errors";
import {
  formatDateTime,
  fromDateTimeInput,
  resolveTimeZone,
  timeZoneLabel,
} from "../../utils/format";
import { useGetLocationsQuery } from "../catalog/catalogApi";
import styles from "../orders/OrderForms.module.css";
import { useGetOrderQuery } from "../orders/ordersApi";
import { useGetReceiptsQuery } from "../supply/supplyApi";
import { useExpediteReceiptMutation } from "./exceptionsApi";

export function ExpediteReceiptDialog({
  open,
  orderId,
  lineId,
  onClose,
}: {
  open: boolean;
  orderId: number;
  lineId: number;
  onClose: () => void;
}) {
  const { data: order } = useGetOrderQuery(orderId);
  const { data: receipts = [] } = useGetReceiptsQuery({});
  const { data: locations = [] } = useGetLocationsQuery();
  const [expedite, { isLoading }] = useExpediteReceiptMutation();
  const { getKey, renewKey } = useIdempotentKey();

  const line = order?.lines.find((l) => l.id === lineId);
  const receiptIds = new Set(
    (line?.allocations ?? []).map((a) => a.receipt_id).filter((x): x is number => x !== null),
  );
  const lineReceipts = receipts.filter((r) => receiptIds.has(r.id));

  const [receiptId, setReceiptId] = useState("");
  const [newEta, setNewEta] = useState("");
  const [reason, setReason] = useState("");
  const [errMsg, setErrMsg] = useState<string | null>(null);

  const selected = lineReceipts.find((r) => r.id === Number(receiptId));
  const zoneFor = (id: number | undefined) =>
    resolveTimeZone(locations.find((l) => l.id === id)?.timezone);
  const timeZone = zoneFor(selected?.location_id);

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setErrMsg(null);
    if (!selected || !newEta || !reason.trim()) {
      setErrMsg("Select a receipt, new earlier arrival time, and reason.");
      return;
    }
    let expectedArrival: string;
    try {
      expectedArrival = fromDateTimeInput(newEta, timeZone);
    } catch (err) {
      setErrMsg(err instanceof Error ? err.message : "Enter a valid arrival time.");
      return;
    }
    try {
      await expedite({
        receipt_id: selected.id,
        receipt_version: selected.version,
        new_expected_arrival_time: expectedArrival,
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
    <Dialog open={open} title="Expedite Receipt" onClose={onClose}>
      <form onSubmit={handleSubmit} className={styles.form}>
        {errMsg && (
          <p className={styles.serverError} role="alert">
            {errMsg}
          </p>
        )}
        <FormField id="exp-rec" label="Allocated Receipt">
          <select
            id="exp-rec"
            value={receiptId}
            onChange={(e) => {
              setReceiptId(e.target.value);
              renewKey();
            }}
          >
            <option value="">Select receipt</option>
            {lineReceipts.map((r) => (
              <option key={r.id} value={r.id}>
                {r.receipt_code} (ETA:{" "}
                {formatDateTime(r.expected_arrival_time, zoneFor(r.location_id))})
              </option>
            ))}
          </select>
        </FormField>
        <FormField id="exp-eta" label={"New Earlier Arrival (" + timeZoneLabel(timeZone) + ")"}>
          <input
            id="exp-eta"
            type="datetime-local"
            value={newEta}
            onChange={(e) => {
              setNewEta(e.target.value);
              renewKey();
            }}
          />
        </FormField>
        <FormField id="exp-reason" label="Reason">
          <input
            id="exp-reason"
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
            {isLoading ? "Expediting..." : "Expedite"}
          </button>
        </div>
      </form>
    </Dialog>
  );
}
