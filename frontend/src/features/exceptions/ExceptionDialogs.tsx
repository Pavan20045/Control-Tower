import { useState, type FormEvent } from "react";
import { Dialog } from "../../components/Dialog";
import { FormField } from "../../components/FormField";
import { ViewState } from "../../components/ViewState";
import { useIdempotentKey } from "../../hooks/useIdempotentMutation";
import type { ExceptionSummary } from "../../types/api";
import { parseApiError } from "../../utils/errors";
import { useGetOrderQuery, useSplitShipmentMutation } from "../orders/ordersApi";
import styles from "../orders/OrderForms.module.css";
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

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setErrMsg(null);
    if (!selected || !newEta || !reason.trim()) {
      setErrMsg("Select a receipt, new earlier arrival time, and reason.");
      return;
    }
    try {
      await expedite({
        receipt_id: selected.id,
        receipt_version: selected.version,
        new_expected_arrival_time: newEta.length === 16 ? `${newEta}:00` : newEta,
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
                {r.receipt_code} (ETA: {r.expected_arrival_time.slice(0, 16)})
              </option>
            ))}
          </select>
        </FormField>
        <FormField id="exp-eta" label="New Earlier Arrival">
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

export function SplitShipmentDialog({
  open,
  orderId,
  onClose,
}: {
  open: boolean;
  orderId: number;
  onClose: () => void;
}) {
  const { data: order } = useGetOrderQuery(orderId);
  const [split, { isLoading }] = useSplitShipmentMutation();
  const { getKey, renewKey } = useIdempotentKey();
  const [reason, setReason] = useState("");
  const [errMsg, setErrMsg] = useState<string | null>(null);

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setErrMsg(null);
    if (!order || !reason.trim()) {
      setErrMsg("Enter a reason.");
      return;
    }
    try {
      await split({
        order_id: order.id,
        order_version: order.version,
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
    <Dialog open={open} title="Split Shipment" onClose={onClose}>
      <form onSubmit={handleSubmit} className={styles.form}>
        {errMsg && (
          <p className={styles.serverError} role="alert">
            {errMsg}
          </p>
        )}
        <FormField id="spl-reason" label="Reason">
          <input
            id="spl-reason"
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
            {isLoading ? "Shipping..." : "Ship Available"}
          </button>
        </div>
      </form>
    </Dialog>
  );
}

export function ExplainExceptionDialog({
  open,
  summary,
  isLoading,
  error,
  onClose,
}: {
  open: boolean;
  summary: ExceptionSummary | null;
  isLoading: boolean;
  error: string | null;
  onClose: () => void;
}) {
  return (
    <Dialog open={open} title="Exception Summary (Advisory only)" onClose={onClose}>
      {isLoading && <ViewState state={{ status: "loading", label: "Generating summary..." }} />}
      {error && (
        <p className={styles.serverError} role="alert">
          {error}
        </p>
      )}
      {summary && (
        <div style={{ display: "flex", flexDirection: "column", gap: "0.75rem" }}>
          <div>
            <strong>What happened:</strong>
            <p style={{ margin: "0.25rem 0" }}>{summary.what_happened}</p>
          </div>
          <div>
            <strong>Current plan:</strong>
            <p style={{ margin: "0.25rem 0" }}>{summary.current_plan}</p>
          </div>
          <div>
            <strong>Next best actions (Advisory only):</strong>
            <ul>
              {summary.next_best_actions.map((act, i) => (
                <li key={i}>{act}</li>
              ))}
            </ul>
          </div>
        </div>
      )}
    </Dialog>
  );
}
