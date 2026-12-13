import { useRef, useState, type FormEvent } from "react";
import { useIdempotentKey } from "../../hooks/useIdempotentMutation";
import { Dialog } from "../../components/Dialog";
import { FormField } from "../../components/FormField";
import type { Location, Sku } from "../../types/api";
import { dateOfInstant, todayInTimeZone } from "../../utils/format";
import { purchaseArrival, positiveQuantity, warehouseZone } from "./purchaseOrderLines";
import {
  PurchaseOrderConfirmationFields,
  type ConfirmationLine,
} from "./PurchaseOrderConfirmationFields";
import type { PurchaseOrder, PurchaseOrderDecision } from "./procurementApi";

interface Props {
  order: PurchaseOrder;
  action: "confirm" | "cancel";
  error: string | null;
  pending: boolean;
  locations: Location[];
  skus: Sku[];
  onClose: () => void;
  onSubmit: (decision: PurchaseOrderDecision, key: string) => Promise<void>;
}

function confirmationLines(
  order: PurchaseOrder,
  skus: Sku[],
  locations: Location[],
): ConfirmationLine[] {
  return order.lines.map((line) => {
    const zone = warehouseZone(locations, line.location_id);
    return {
      line_id: line.id,
      name: skus.find((sku) => sku.id === line.sku_id)?.sku_code ?? `SKU #${line.sku_id}`,
      warehouse:
        locations.find((location) => location.id === line.location_id)?.code ??
        `Warehouse #${line.location_id}`,
      zone,
      qty: String(line.ordered_qty),
      date: dateOfInstant(line.expected_arrival_time, zone) || todayInTimeZone(zone),
    };
  });
}

export function PurchaseOrderDecisionDialog({
  order,
  action,
  error,
  pending,
  skus,
  locations,
  onClose,
  onSubmit,
}: Props) {
  const [lines, setLines] = useState(() => confirmationLines(order, skus, locations));
  const [reason, setReason] = useState("");
  const [invalid, setInvalid] = useState("");
  const gate = useRef(false);
  const lastPayload = useRef("");
  const { getKey, renewKey } = useIdempotentKey();
  const close = () => {
    if (!gate.current && !pending) onClose();
  };
  const confirm = action === "confirm";

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (gate.current || pending) return;
    setInvalid("");
    gate.current = true;
    try {
      if (!reason.trim())
        throw new Error(
          confirm ? "Confirmation reason is required." : "Cancellation reason is required.",
        );
      const payload: PurchaseOrderDecision = {
        reason: reason.trim(),
        lines: confirm
          ? lines.map((line) => ({
              line_id: line.line_id,
              confirmed_qty: positiveQuantity(line.qty),
              expected_arrival_time: purchaseArrival(line.date, line.zone),
            }))
          : undefined,
      };
      const serialized = JSON.stringify(payload);
      if (lastPayload.current !== serialized) renewKey();
      lastPayload.current = serialized;
      await onSubmit(payload, getKey());
    } catch (error) {
      setInvalid(error instanceof Error ? error.message : "The request could not be completed.");
    } finally {
      gate.current = false;
    }
  }

  return (
    <Dialog
      open
      title={`${confirm ? "Confirm Supplier" : "Cancel Purchase Order"} — ${order.po_number}`}
      onClose={close}
    >
      <form onSubmit={submit} style={{ display: "grid", gap: "0.75rem" }}>
        {confirm &&
          lines.map((line) => (
            <PurchaseOrderConfirmationFields
              key={line.line_id}
              line={line}
              onChange={(patch) =>
                setLines((items) =>
                  items.map((item) =>
                    item.line_id === line.line_id ? { ...item, ...patch } : item,
                  ),
                )
              }
            />
          ))}
        {!confirm && order.status === "PARTIALLY_RECEIVED" && (
          <p>Only outstanding quantities will be canceled. Received stock is not reversed.</p>
        )}
        <FormField
          label={confirm ? "Confirmation Reason" : "Cancellation Reason"}
          id="po-decision-reason"
        >
          <input
            id="po-decision-reason"
            value={reason}
            onChange={(event) => setReason(event.target.value)}
            required
          />
        </FormField>
        {(invalid || error) && <p role="alert">{invalid || error}</p>}
        <div style={{ display: "flex", justifyContent: "flex-end", gap: "0.5rem" }}>
          <button type="button" onClick={close} disabled={pending}>
            {confirm ? "Cancel" : "Keep Purchase Order"}
          </button>
          <button type="submit" disabled={pending}>
            {pending
              ? "Saving..."
              : confirm
                ? "Confirm & Generate Receipt"
                : "Confirm Cancellation"}
          </button>
        </div>
      </form>
    </Dialog>
  );
}
