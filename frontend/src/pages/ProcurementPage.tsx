import { useRef, useState } from "react";
import { useSelector } from "react-redux";
import { Dialog } from "../components/Dialog";
import { FormField } from "../components/FormField";
import { Select } from "../components/Select";
import { StatusText } from "../components/StatusText";
import { ViewState } from "../components/ViewState";
import { SignInNotice, useReviewerSignIn } from "../features/auth/ReviewerAccess";
import { selectIsGuest, selectIsPlanner } from "../features/auth/authSlice";
import { useGetLocationsQuery, useGetSkusQuery } from "../features/catalog/catalogApi";
import {
  useCreatePurchaseOrderMutation,
  useCreateSupplierMutation,
  useGetNextPoNumberQuery,
  useGetPurchaseOrdersQuery,
  useGetSuppliersQuery,
  useTransitionPurchaseOrderMutation,
  type PurchaseOrder,
} from "../features/procurement/procurementApi";
import { parseApiError } from "../utils/errors";
import {
  dateOfInstant,
  formatDateOnly,
  fromDateTimeInput,
  resolveTimeZone,
  timeZoneLabel,
  todayInTimeZone,
} from "../utils/format";

export function ProcurementPage() {
  const isPlanner = useSelector(selectIsPlanner);
  const isGuest = useSelector(selectIsGuest);
  const signIn = useReviewerSignIn();
  const [tab, setTab] = useState<"suppliers" | "pos">("pos");
  const [q, setQ] = useState("");
  const [poStatus, setPoStatus] = useState("");
  const [supOpen, setSupOpen] = useState(false);
  const [poOpen, setPoOpen] = useState(false);

  const supQuery = useGetSuppliersQuery({ q: q || undefined }, { skip: isGuest });
  const poQuery = useGetPurchaseOrdersQuery(
    {
      status: poStatus || undefined,
      q: q || undefined,
    },
    { skip: isGuest },
  );
  const { data: skus = [] } = useGetSkusQuery();
  const { data: locs = [] } = useGetLocationsQuery();
  const zoneFor = (id: number | undefined) =>
    resolveTimeZone(locs.find((l) => l.id === id)?.timezone);

  const [createSupplier, { isLoading: creatingSup }] = useCreateSupplierMutation();
  const [createPo, { isLoading: creatingPo }] = useCreatePurchaseOrderMutation();
  const [transitionPo, { isLoading: transitionPending }] = useTransitionPurchaseOrderMutation();
  const transitionLock = useRef(false);
  const [transitionError, setTransitionError] = useState<string | null>(null);
  const actionsDisabled = transitionPending || poQuery.isFetching || poQuery.isError;

  const [supCode, setSupCode] = useState("");
  const [supName, setSupName] = useState("");
  const [supEmail, setSupEmail] = useState("");
  const [supErr, setSupErr] = useState<string | null>(null);

  const nextPoQuery = useGetNextPoNumberQuery(undefined, { skip: !poOpen });
  const generatedPoNumber = nextPoQuery.data?.po_number ?? "PO-1001";
  const [poSupplierId, setPoSupplierId] = useState("");
  const [poSkuId, setPoSkuId] = useState("");
  const [poLocId, setPoLocId] = useState("");
  const [poQty, setPoQty] = useState("10");
  const [poEta, setPoEta] = useState("");
  const poTimeZone = zoneFor(Number(poLocId));
  const [poErr, setPoErr] = useState<string | null>(null);
  const [confirmTarget, setConfirmTarget] = useState<{
    id: number;
    poNumber: string;
    version: number;
    timeZone: string;
  } | null>(null);
  const [confirmQty, setConfirmQty] = useState("10");
  const [confirmEta, setConfirmEta] = useState("");
  const [confirmReason, setConfirmReason] = useState("");
  const [confirmErr, setConfirmErr] = useState<string | null>(null);

  const suppliers = supQuery.data ?? [];
  const pos = poQuery.data ?? [];

  async function transitionRow(po: PurchaseOrder, action: "approve" | "cancel") {
    if (transitionLock.current || actionsDisabled) return;
    transitionLock.current = true;
    setTransitionError(null);
    try {
      await transitionPo({
        id: po.id,
        action,
        version: po.version,
        reason: action === "cancel" ? "Canceled by planner" : undefined,
        idempotencyKey: crypto.randomUUID(),
      }).unwrap();
    } catch (error) {
      setTransitionError(`${po.po_number}: ${parseApiError(error).message}`);
      // The API's transition invalidation refreshes the current order list on a conflict.
    } finally {
      transitionLock.current = false;
    }
  }

  return (
    <section style={{ display: "flex", flexDirection: "column", gap: "1.25rem" }}>
      <div
        style={{
          background: "linear-gradient(135deg, #3e362e, #865d36, #ac8968)",
          color: "#ffffff",
          borderRadius: 12,
          padding: "1.35rem 1.6rem",
          display: "flex",
          justifyContent: "space-between",
          alignItems: "center",
          flexWrap: "wrap",
          gap: "1rem",
        }}
      >
        <div>
          <div
            style={{ fontSize: "0.72rem", fontWeight: 700, letterSpacing: "0.08em", opacity: 0.85 }}
          >
            PROCUREMENT
          </div>
          <h1 style={{ margin: "0.2rem 0 0", fontSize: "1.6rem" }}>Procurement</h1>
          <p style={{ margin: "0.25rem 0 0", opacity: 0.9, fontSize: "0.92rem" }}>
            Manage suppliers, purchase orders, and inbound replenishment.
          </p>
        </div>
        {(isPlanner || isGuest) && (
          <div style={{ display: "flex", gap: "0.5rem" }}>
            <button type="button" onClick={isGuest ? signIn : () => setSupOpen(true)}>
              + Add Supplier
            </button>
            <button type="button" onClick={isGuest ? signIn : () => setPoOpen(true)}>
              + New Purchase Order
            </button>
          </div>
        )}
      </div>

      <div style={{ display: "flex", gap: "0.5rem", flexWrap: "wrap", alignItems: "center" }}>
        <button
          type="button"
          onClick={() => setTab("pos")}
          style={{
            background: tab === "pos" ? "var(--accent-primary)" : "var(--bg-surface)",
            color: tab === "pos" ? "#ffffff" : "var(--text-primary)",
          }}
        >
          Purchase Orders{!isGuest && " (" + pos.length + ")"}
        </button>
        <button
          type="button"
          onClick={() => setTab("suppliers")}
          style={{
            background: tab === "suppliers" ? "var(--accent-primary)" : "var(--bg-surface)",
            color: tab === "suppliers" ? "#ffffff" : "var(--text-primary)",
          }}
        >
          Suppliers{!isGuest && " (" + suppliers.length + ")"}
        </button>
        <input
          type="search"
          placeholder="Search..."
          value={q}
          onChange={(e) => setQ(e.target.value)}
        />
        {tab === "pos" && (
          <Select
            aria-label="PO Status"
            value={poStatus}
            onChange={setPoStatus}
            options={[
              { value: "", label: "All statuses" },
              { value: "DRAFT", label: "Draft" },
              { value: "APPROVED", label: "Approved" },
              { value: "ORDERED", label: "Ordered" },
              { value: "SUPPLIER_CONFIRMED", label: "Supplier Confirmed" },
              { value: "RECEIVED", label: "Received" },
              { value: "CANCELED", label: "Canceled" },
            ]}
          />
        )}
      </div>

      {isGuest && (
        <SignInNotice>
          {tab === "suppliers"
            ? "Sign in to view supplier records and contacts. Planners can add suppliers."
            : "Sign in to view purchase orders. Planners can create and manage orders."}
        </SignInNotice>
      )}
      {!isGuest && tab === "suppliers" && (
        <div
          style={{
            background: "var(--bg-surface)",
            border: "1px solid var(--border-default)",
            borderRadius: 12,
            padding: "1rem",
          }}
        >
          {supQuery.isLoading && <ViewState state={{ status: "loading" }} />}
          {supQuery.isError && (
            <ViewState
              state={{
                status: "error",
                message: parseApiError(supQuery.error).message,
                onRetry: supQuery.refetch,
              }}
            />
          )}
          {!supQuery.isLoading && !supQuery.isError && suppliers.length === 0 && (
            <ViewState state={{ status: "empty", title: "No suppliers found." }} />
          )}
          {!supQuery.isError && suppliers.length > 0 && (
            <table style={{ width: "100%", borderCollapse: "collapse" }}>
              <thead>
                <tr>
                  <th style={{ textAlign: "left", padding: "0.5rem" }}>Code</th>
                  <th style={{ textAlign: "left", padding: "0.5rem" }}>Name</th>
                  <th style={{ textAlign: "left", padding: "0.5rem" }}>Email</th>
                </tr>
              </thead>
              <tbody>
                {suppliers.map((s) => (
                  <tr key={s.id} style={{ borderTop: "1px solid var(--border-default)" }}>
                    <td style={{ padding: "0.5rem", fontWeight: 600 }}>{s.code}</td>
                    <td style={{ padding: "0.5rem" }}>{s.name}</td>
                    <td style={{ padding: "0.5rem" }}>{s.contact_email ?? "—"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
      )}

      {!isGuest && tab === "pos" && (
        <div
          style={{
            background: "var(--bg-surface)",
            border: "1px solid var(--border-default)",
            borderRadius: 12,
            padding: "1rem",
          }}
        >
          {poQuery.isLoading && <ViewState state={{ status: "loading" }} />}
          {transitionError && <ViewState state={{ status: "error", message: transitionError }} />}
          {poQuery.isError && (
            <ViewState
              state={{
                status: "error",
                message: parseApiError(poQuery.error).message,
                onRetry: poQuery.refetch,
              }}
            />
          )}
          {!poQuery.isLoading && !poQuery.isError && pos.length === 0 && (
            <ViewState state={{ status: "empty", title: "No purchase orders found." }} />
          )}
          {!poQuery.isError && pos.length > 0 && (
            <table style={{ width: "100%", borderCollapse: "collapse" }}>
              <thead>
                <tr>
                  <th style={{ textAlign: "left", padding: "0.5rem" }}>PO #</th>
                  <th style={{ textAlign: "left", padding: "0.5rem" }}>Status</th>
                  <th style={{ textAlign: "right", padding: "0.5rem" }}>Lines</th>
                  <th style={{ textAlign: "left", padding: "0.5rem" }}>ETA</th>
                  {isPlanner && <th style={{ textAlign: "right", padding: "0.5rem" }}>Actions</th>}
                </tr>
              </thead>
              <tbody>
                {pos.map((p) => (
                  <tr key={p.id} style={{ borderTop: "1px solid var(--border-default)" }}>
                    <td style={{ padding: "0.5rem", fontWeight: 600 }}>{p.po_number}</td>
                    <td style={{ padding: "0.5rem" }}>
                      <StatusText value={p.status} />
                    </td>
                    <td style={{ textAlign: "right", padding: "0.5rem" }}>{p.lines.length}</td>
                    <td style={{ padding: "0.5rem" }}>
                      {p.lines[0]
                        ? formatDateOnly(dateOfInstant(p.lines[0].expected_arrival_time))
                        : "—"}
                    </td>
                    {isPlanner && (
                      <td
                        style={{
                          textAlign: "right",
                          padding: "0.5rem",
                          display: "flex",
                          gap: "0.35rem",
                          justifyContent: "flex-end",
                        }}
                      >
                        {p.status === "DRAFT" && (
                          <button
                            type="button"
                            disabled={actionsDisabled}
                            onClick={() => void transitionRow(p, "approve")}
                          >
                            Approve
                          </button>
                        )}
                        {(p.status === "APPROVED" || p.status === "ORDERED") && (
                          <button
                            type="button"
                            disabled={actionsDisabled}
                            onClick={() => {
                              setTransitionError(null);
                              const timeZone = zoneFor(p.lines[0]?.location_id);
                              setConfirmTarget({
                                id: p.id,
                                poNumber: p.po_number,
                                version: p.version,
                                timeZone,
                              });
                              setConfirmQty(String(p.lines[0]?.ordered_qty ?? 10));
                              setConfirmEta(
                                dateOfInstant(p.lines[0]?.expected_arrival_time, timeZone) ||
                                  todayInTimeZone(timeZone),
                              );
                              setConfirmReason("");
                              setConfirmErr(null);
                            }}
                          >
                            Confirm Supplier
                          </button>
                        )}
                        {p.status !== "RECEIVED" && p.status !== "CANCELED" && (
                          <button
                            type="button"
                            disabled={actionsDisabled}
                            onClick={() => void transitionRow(p, "cancel")}
                          >
                            Cancel
                          </button>
                        )}
                      </td>
                    )}
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
      )}

      <Dialog open={supOpen} onClose={() => setSupOpen(false)} title="Create Supplier">
        <form
          onSubmit={async (e) => {
            e.preventDefault();
            setSupErr(null);
            try {
              await createSupplier({
                code: supCode.trim(),
                name: supName.trim(),
                contact_email: supEmail.trim() || undefined,
                idempotencyKey: crypto.randomUUID(),
              }).unwrap();
              setSupCode("");
              setSupName("");
              setSupEmail("");
              setSupOpen(false);
            } catch (err) {
              setSupErr(parseApiError(err).message);
            }
          }}
          style={{ display: "grid", gap: "0.75rem" }}
        >
          <FormField label="Code" id="sup-code">
            <input
              id="sup-code"
              value={supCode}
              onChange={(e) => setSupCode(e.target.value)}
              required
            />
          </FormField>
          <FormField label="Name" id="sup-name">
            <input
              id="sup-name"
              value={supName}
              onChange={(e) => setSupName(e.target.value)}
              required
            />
          </FormField>
          <FormField label="Email" id="sup-email">
            <input id="sup-email" value={supEmail} onChange={(e) => setSupEmail(e.target.value)} />
          </FormField>
          {supErr && <p role="alert">{supErr}</p>}
          <button type="submit" disabled={creatingSup}>
            {creatingSup ? "Creating..." : "Create Supplier"}
          </button>
        </form>
      </Dialog>

      <Dialog open={poOpen} onClose={() => setPoOpen(false)} title="Create Purchase Order">
        <form
          onSubmit={async (e) => {
            e.preventDefault();
            setPoErr(null);
            const qty = Number(poQty.trim());
            if (!poQty.trim() || !Number.isInteger(qty) || qty < 1) {
              setPoErr("Quantity must be a positive whole number.");
              return;
            }
            try {
              await createPo({
                supplier_id: Number(poSupplierId),
                lines: [
                  {
                    sku_id: Number(poSkuId),
                    location_id: Number(poLocId),
                    ordered_qty: qty,
                    expected_arrival_time: fromDateTimeInput(
                      (poEta || todayInTimeZone(poTimeZone)) + "T12:00",
                      poTimeZone,
                    ),
                  },
                ],
                idempotencyKey: crypto.randomUUID(),
              }).unwrap();
              setPoOpen(false);
            } catch (err) {
              setPoErr(parseApiError(err).message);
            }
          }}
          style={{ display: "grid", gap: "0.75rem" }}
        >
          <FormField label="PO Number" id="po-num">
            <input id="po-num" value={generatedPoNumber} readOnly aria-readonly="true" />
          </FormField>
          <FormField label="Supplier" id="po-sup">
            {suppliers.length === 0 ? (
              <p style={{ color: "var(--text-muted)", fontSize: "0.875rem", margin: 0 }}>
                No suppliers available. Create a supplier in the Suppliers tab first.
              </p>
            ) : (
              <Select
                id="po-sup"
                value={poSupplierId}
                onChange={setPoSupplierId}
                options={[
                  { value: "", label: "Select supplier" },
                  ...suppliers.map((s) => ({
                    value: String(s.id),
                    label: `${s.name} (${s.code})`,
                  })),
                ]}
              />
            )}
          </FormField>
          <FormField label="SKU" id="po-sku">
            <Select
              id="po-sku"
              value={poSkuId}
              onChange={setPoSkuId}
              options={[
                { value: "", label: "Select SKU" },
                ...skus.map((s) => ({ value: String(s.id), label: `${s.name} (${s.sku_code})` })),
              ]}
            />
          </FormField>
          <FormField label="Warehouse" id="po-loc">
            <Select
              id="po-loc"
              value={poLocId}
              onChange={setPoLocId}
              options={[
                { value: "", label: "Select warehouse" },
                ...locs.map((l) => ({ value: String(l.id), label: `${l.name} (${l.code})` })),
              ]}
            />
          </FormField>
          <FormField label="Quantity" id="po-qty">
            <input
              id="po-qty"
              type="text"
              inputMode="numeric"
              value={poQty}
              onChange={(e) => setPoQty(e.target.value)}
            />
          </FormField>
          <FormField
            label={"Expected Arrival (12:00 " + timeZoneLabel(poTimeZone) + ")"}
            id="po-eta"
          >
            <input
              id="po-eta"
              type="date"
              value={poEta || todayInTimeZone(poTimeZone)}
              onChange={(e) => setPoEta(e.target.value)}
            />
          </FormField>
          {poErr && <p role="alert">{poErr}</p>}
          <button type="submit" disabled={creatingPo}>
            {creatingPo ? "Creating..." : "Create Purchase Order"}
          </button>
        </form>
      </Dialog>
      <Dialog
        open={confirmTarget !== null}
        title={`Confirm Supplier — ${confirmTarget?.poNumber ?? ""}`}
        onClose={() => {
          if (!transitionLock.current) setConfirmTarget(null);
        }}
      >
        <form
          onSubmit={async (e) => {
            e.preventDefault();
            if (!confirmTarget || transitionLock.current || actionsDisabled) return;
            const qty = Number(confirmQty.trim());
            if (!confirmQty.trim() || !Number.isInteger(qty) || qty < 1) {
              setConfirmErr("Confirmed quantity must be a positive whole number.");
              return;
            }
            if (!confirmReason.trim()) {
              setConfirmErr("Confirmation reason is required.");
              return;
            }
            setConfirmErr(null);
            setTransitionError(null);
            transitionLock.current = true;
            try {
              await transitionPo({
                id: confirmTarget.id,
                action: "confirm",
                version: confirmTarget.version,
                reason: confirmReason.trim(),
                confirmed_qty: qty,
                expected_arrival_time: fromDateTimeInput(
                  confirmEta + "T12:00",
                  confirmTarget.timeZone,
                ),
                idempotencyKey: crypto.randomUUID(),
              }).unwrap();
              setConfirmTarget(null);
            } catch (err) {
              const parsed = parseApiError(err);
              if (parsed.status === 409) {
                setTransitionError(`${confirmTarget.poNumber}: ${parsed.message}`);
                setConfirmTarget(null);
              } else {
                setConfirmErr(err instanceof Error ? err.message : parsed.message);
              }
            } finally {
              transitionLock.current = false;
            }
          }}
          style={{ display: "flex", flexDirection: "column", gap: "0.75rem" }}
        >
          <label>
            Confirmed Quantity
            <input
              type="text"
              inputMode="numeric"
              value={confirmQty}
              onChange={(e) => setConfirmQty(e.target.value)}
              required
            />
          </label>
          <label>
            {"Expected Arrival Date (12:00 " +
              timeZoneLabel(confirmTarget?.timeZone ?? poTimeZone) +
              ")"}
            <input
              type="date"
              value={confirmEta}
              onChange={(e) => setConfirmEta(e.target.value)}
              required
            />
          </label>
          <label>
            Confirmation Reason
            <input
              value={confirmReason}
              onChange={(e) => setConfirmReason(e.target.value)}
              placeholder="e.g., Supplier confirmed 25 units for Dec 20"
              required
            />
          </label>
          {confirmErr && (
            <p role="alert" style={{ color: "var(--color-danger)" }}>
              {confirmErr}
            </p>
          )}
          <div style={{ display: "flex", justifyContent: "flex-end", gap: "0.5rem" }}>
            <button
              type="button"
              disabled={transitionPending}
              onClick={() => setConfirmTarget(null)}
            >
              Cancel
            </button>
            <button type="submit" disabled={actionsDisabled}>
              {transitionPending ? "Confirming..." : "Confirm & Generate Receipt"}
            </button>
          </div>
        </form>
      </Dialog>
    </section>
  );
}
