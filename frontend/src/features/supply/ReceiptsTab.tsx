import { useMemo, useState } from "react";
import { useSelector } from "react-redux";
import { useSearchParams } from "react-router-dom";
import { DataTable, type Column } from "../../components/DataTable";
import { Dialog } from "../../components/Dialog";
import { FormField } from "../../components/FormField";
import { StatusText } from "../../components/StatusText";
import { ViewState } from "../../components/ViewState";
import { useIdempotentKey } from "../../hooks/useIdempotentMutation";
import type { Receipt, ReceiptStatus } from "../../types/api";
import { parseApiError } from "../../utils/errors";
import { formatDateTime, formatNumber, resolveTimeZone } from "../../utils/format";
import { selectIsPlanner } from "../auth/authSlice";
import { useGetLocationsQuery, useGetSkusQuery } from "../catalog/catalogApi";
import { CreateReceiptDialog } from "./CreateReceiptDialog";
import { EditReceiptDialog } from "./EditReceiptDialog";
import { ReceiptFilters } from "./ReceiptFilters";
import { ReceiptRowActions } from "./ReceiptRowActions";
import {
  useCancelReceiptMutation,
  useGetReceiptsQuery,
  useReceiveReceiptMutation,
  useShipInTransitMutation,
} from "./supplyApi";

export function ReceiptsTab() {
  const isPlanner = useSelector(selectIsPlanner);
  const [params, setParams] = useSearchParams();
  const linkedId = params.get("receipt_id");
  const linkedCode = params.get("receipt");
  const hasReceiptLink = linkedId !== null || linkedCode !== null;
  const [skuFilter, setSkuFilter] = useState("");
  const [locFilter, setLocFilter] = useState("");
  const [statusFilter, setStatusFilter] = useState<ReceiptStatus | "">("");

  const [createOpen, setCreateOpen] = useState(false);
  const [editTarget, setEditTarget] = useState<Receipt | null>(null);
  const [confirmReceive, setConfirmReceive] = useState<Receipt | null>(null);
  const [confirmCancel, setConfirmCancel] = useState<Receipt | null>(null);
  const [cancelReason, setCancelReason] = useState("");
  const [actionError, setActionError] = useState<string | null>(null);

  const { data: skus = [] } = useGetSkusQuery();
  const { data: locations = [] } = useGetLocationsQuery();
  const { data, isLoading, isError, error, refetch } = useGetReceiptsQuery({
    sku_id: !hasReceiptLink && skuFilter ? Number(skuFilter) : undefined,
    status: !hasReceiptLink && statusFilter ? statusFilter : undefined,
  });

  const [shipInTransit, { isLoading: shipping }] = useShipInTransitMutation();
  const [receiveReceipt, { isLoading: receiving }] = useReceiveReceiptMutation();
  const [cancelReceipt, { isLoading: canceling }] = useCancelReceiptMutation();
  const { getKey, renewKey } = useIdempotentKey();

  const skuMap = useMemo(() => new Map(skus.map((s) => [s.id, s.sku_code])), [skus]);
  const locMap = useMemo(() => new Map(locations.map((l) => [l.id, l.code])), [locations]);

  const filtered = useMemo(() => {
    if (!data) return [];
    if (linkedId !== null) return data.filter((r) => String(r.id) === linkedId);
    if (linkedCode !== null) {
      return data.filter((r) => r.receipt_code.toLowerCase() === linkedCode.trim().toLowerCase());
    }
    return locFilter ? data.filter((r) => r.location_id === Number(locFilter)) : data;
  }, [data, linkedCode, linkedId, locFilter]);

  function clearReceiptLink() {
    const next = new URLSearchParams(params);
    next.delete("receipt_id");
    next.delete("receipt");
    setParams(next);
  }

  const runAction = async (fn: () => Promise<unknown>) => {
    setActionError(null);
    try {
      await fn();
      renewKey();
    } catch (err) {
      const parsed = parseApiError(err);
      setActionError(parsed.message);
      if (parsed.status === 409) refetch();
    }
  };

  function markInTransit(receipt: Receipt) {
    void runAction(() =>
      shipInTransit({
        id: receipt.id,
        version: receipt.version,
        idempotencyKey: getKey(),
      }).unwrap(),
    );
  }

  const columns: Column<Receipt>[] = [
    { key: "code", header: "Receipt Code", render: (r) => r.receipt_code },
    { key: "sku", header: "SKU", render: (r) => skuMap.get(r.sku_id) ?? `#${r.sku_id}` },
    {
      key: "loc",
      header: "Location",
      render: (r) => locMap.get(r.location_id) ?? `#${r.location_id}`,
    },
    { key: "qty", header: "Qty", align: "end", render: (r) => formatNumber(r.quantity) },
    {
      key: "eta",
      header: "Expected Arrival",
      render: (r) => formatDateTime(r.expected_arrival_time),
    },
    { key: "status", header: "Status", render: (r) => <StatusText value={r.status} /> },
    ...(isPlanner
      ? [
          {
            key: "actions",
            header: "Actions",
            render: (r: Receipt) => (
              <ReceiptRowActions
                receipt={r}
                shipping={shipping}
                onEdit={() => setEditTarget(r)}
                onShip={() => markInTransit(r)}
                onReceive={() => setConfirmReceive(r)}
                onCancel={() => setConfirmCancel(r)}
              />
            ),
          },
        ]
      : []),
  ];

  return (
    <div>
      {hasReceiptLink && (
        <div role="status">
          Viewing a linked receipt.{" "}
          <button type="button" onClick={clearReceiptLink}>
            Show all receipts
          </button>
        </div>
      )}
      <ReceiptFilters
        hasReceiptLink={hasReceiptLink}
        skuFilter={skuFilter}
        locFilter={locFilter}
        statusFilter={statusFilter}
        skus={skus}
        locations={locations}
        setSkuFilter={setSkuFilter}
        setLocFilter={setLocFilter}
        setStatusFilter={setStatusFilter}
        onCreate={isPlanner ? () => setCreateOpen(true) : undefined}
      />

      {actionError && (
        <p role="alert" style={{ color: "var(--status-danger-fg)", fontWeight: 600 }}>
          {actionError}
        </p>
      )}

      {isLoading && <ViewState state={{ status: "loading", label: "Loading receipts..." }} />}
      {isError && (
        <ViewState
          state={{ status: "error", message: parseApiError(error).message, onRetry: refetch }}
        />
      )}
      {!isLoading && !isError && filtered.length === 0 && (
        <ViewState state={{ status: "empty", title: "No receipts found" }} />
      )}
      {!isLoading && !isError && filtered.length > 0 && (
        <ViewState
          state={{
            status: "ready",
            children: <DataTable rows={filtered} columns={columns} getRowKey={(r) => r.id} />,
          }}
        />
      )}

      <CreateReceiptDialog open={createOpen} onClose={() => setCreateOpen(false)} />
      {editTarget && (
        <EditReceiptDialog
          receipt={editTarget}
          timeZone={resolveTimeZone(
            locations.find((l) => l.id === editTarget.location_id)?.timezone,
          )}
          onClose={() => setEditTarget(null)}
          onConflict={refetch}
        />
      )}

      <Dialog
        open={confirmReceive !== null}
        title="Confirm Receive"
        onClose={() => setConfirmReceive(null)}
      >
        <p>
          Receive {confirmReceive?.receipt_code} ({confirmReceive?.quantity} units)? This will
          increase on-hand inventory.
        </p>
        <div style={{ display: "flex", gap: "0.5rem", justifyContent: "flex-end" }}>
          <button type="button" onClick={() => setConfirmReceive(null)}>
            Back
          </button>
          <button
            type="button"
            disabled={receiving}
            onClick={() =>
              confirmReceive &&
              runAction(async () => {
                await receiveReceipt({
                  id: confirmReceive.id,
                  version: confirmReceive.version,
                  idempotencyKey: getKey(),
                }).unwrap();
                setConfirmReceive(null);
              })
            }
          >
            {receiving ? "Receiving..." : "Confirm Receive"}
          </button>
        </div>
      </Dialog>

      <Dialog
        open={confirmCancel !== null}
        title="Cancel Receipt"
        onClose={() => setConfirmCancel(null)}
      >
        <FormField id="rec-cancel-reason" label="Cancellation Reason">
          <input
            id="rec-cancel-reason"
            type="text"
            value={cancelReason}
            onChange={(e) => setCancelReason(e.target.value)}
          />
        </FormField>
        <div
          style={{
            display: "flex",
            gap: "0.5rem",
            justifyContent: "flex-end",
            marginBlockStart: "1rem",
          }}
        >
          <button type="button" onClick={() => setConfirmCancel(null)}>
            Back
          </button>
          <button
            type="button"
            disabled={canceling || !cancelReason.trim()}
            onClick={() =>
              confirmCancel &&
              runAction(async () => {
                await cancelReceipt({
                  id: confirmCancel.id,
                  version: confirmCancel.version,
                  reason: cancelReason.trim(),
                  idempotencyKey: getKey(),
                }).unwrap();
                setConfirmCancel(null);
                setCancelReason("");
              })
            }
          >
            {canceling ? "Canceling..." : "Confirm Cancel"}
          </button>
        </div>
      </Dialog>
    </div>
  );
}
