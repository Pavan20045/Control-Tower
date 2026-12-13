import { useRef, useState, type FormEvent } from "react";
import { useIdempotentKey } from "../../hooks/useIdempotentMutation";
import { Dialog } from "../../components/Dialog";
import { FormField } from "../../components/FormField";
import { Select } from "../../components/Select";
import type { Location, Sku } from "../../types/api";
import { parseApiError } from "../../utils/errors";
import {
  useCreatePurchaseOrderMutation,
  useGetNextPoNumberQuery,
  useGetSuppliersQuery,
} from "./procurementApi";
import { createPurchaseLine, emptyPurchaseOrderLine } from "./purchaseOrderLines";
import { PurchaseOrderLineFields } from "./PurchaseOrderLineFields";

interface Props {
  skus: Sku[];
  locations: Location[];
  onClose: () => void;
}

export function CreatePurchaseOrderDialog({ skus, locations, onClose }: Props) {
  const [supplier, setSupplier] = useState("");
  const [lines, setLines] = useState(() => [emptyPurchaseOrderLine()]);
  const [error, setError] = useState("");
  const [create, { isLoading }] = useCreatePurchaseOrderMutation();
  const { data: next } = useGetNextPoNumberQuery();
  const {
    data: suppliers = [],
    isLoading: suppliersLoading,
    isError,
    refetch,
  } = useGetSuppliersQuery({});
  const gate = useRef(false);
  const lastPayload = useRef("");
  const { getKey, renewKey } = useIdempotentKey();
  const close = () => {
    if (!gate.current) onClose();
  };

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (gate.current) return;
    setError("");
    gate.current = true;
    try {
      if (!supplier) throw new Error("Select a supplier.");
      const payload = {
        supplier_id: Number(supplier),
        lines: lines.map((line) => createPurchaseLine(line, locations)),
      };
      const serialized = JSON.stringify(payload);
      if (lastPayload.current !== serialized) renewKey();
      lastPayload.current = serialized;
      await create({ ...payload, idempotencyKey: getKey() }).unwrap();
      onClose();
    } catch (error) {
      setError(error instanceof Error ? error.message : parseApiError(error).message);
    } finally {
      gate.current = false;
    }
  }

  return (
    <Dialog open title="Create Purchase Order" onClose={close}>
      <form onSubmit={submit} style={{ display: "grid", gap: "0.75rem" }}>
        <FormField label="PO Number" id="po-num">
          <input id="po-num" value={next?.po_number ?? "Assigned on save"} readOnly />
        </FormField>
        <FormField label="Supplier" id="po-sup">
          <Select
            id="po-sup"
            value={supplier}
            onChange={setSupplier}
            options={[
              { value: "", label: "Select supplier" },
              ...suppliers.map((item) => ({
                value: String(item.id),
                label: `${item.name} (${item.code})`,
              })),
            ]}
          />
        </FormField>
        {suppliersLoading && <p role="status">Loading suppliers…</p>}
        {isError && (
          <button type="button" onClick={refetch}>
            Retry loading suppliers
          </button>
        )}
        {lines.map((line, index) => (
          <PurchaseOrderLineFields
            key={line.key}
            line={line}
            number={index + 1}
            skus={skus}
            locations={locations}
            onChange={(patch) =>
              setLines((rows) =>
                rows.map((row) => (row.key === line.key ? { ...row, ...patch } : row)),
              )
            }
            remove={
              lines.length > 1
                ? () => setLines((rows) => rows.filter((row) => row.key !== line.key))
                : undefined
            }
          />
        ))}
        <button
          type="button"
          onClick={() => setLines((rows) => [...rows, emptyPurchaseOrderLine()])}
        >
          Add Line
        </button>
        {error && <p role="alert">{error}</p>}
        <button type="submit" disabled={isLoading}>
          {isLoading ? "Creating..." : "Create Purchase Order"}
        </button>
      </form>
    </Dialog>
  );
}
