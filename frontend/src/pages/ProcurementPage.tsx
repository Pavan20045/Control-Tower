import { useRef, useState } from "react";
import { useSelector } from "react-redux";
import { Dialog } from "../components/Dialog";
import { FormField } from "../components/FormField";
import { Select } from "../components/Select";
import { ViewState } from "../components/ViewState";
import { SignInNotice, useReviewerSignIn } from "../features/auth/ReviewerAccess";
import { selectIsGuest, selectIsPlanner } from "../features/auth/authSlice";
import { useGetLocationsQuery, useGetSkusQuery } from "../features/catalog/catalogApi";
import {
  useCreateSupplierMutation,
  useGetPurchaseOrdersQuery,
  useGetSuppliersQuery,
  useTransitionPurchaseOrderMutation,
  type PurchaseOrder,
  type PurchaseOrderDecision,
} from "../features/procurement/procurementApi";
import { parseApiError } from "../utils/errors";
import { CreatePurchaseOrderDialog } from "../features/procurement/CreatePurchaseOrderDialog";
import { PurchaseOrderDecisionDialog } from "../features/procurement/PurchaseOrderDecisionDialog";
import { PurchaseOrdersTable } from "../features/procurement/PurchaseOrdersTable";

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
  const [createSupplier, { isLoading: creatingSup }] = useCreateSupplierMutation();
  const [transitionPo, { isLoading: transitionPending }] = useTransitionPurchaseOrderMutation();
  const transitionLock = useRef(false);
  const [transitionError, setTransitionError] = useState<string | null>(null);
  const actionsDisabled = transitionPending || poQuery.isFetching || poQuery.isError;

  const [supCode, setSupCode] = useState("");
  const [supName, setSupName] = useState("");
  const [supEmail, setSupEmail] = useState("");
  const [supErr, setSupErr] = useState<string | null>(null);

  const [decision, setDecision] = useState<{
    order: PurchaseOrder;
    action: "confirm" | "cancel";
  } | null>(null);
  const [decisionError, setDecisionError] = useState<string | null>(null);

  function openDecision(order: PurchaseOrder, action: "confirm" | "cancel") {
    setTransitionError(null);
    setDecisionError(null);
    setDecision({ order, action });
  }

  const suppliers = supQuery.data ?? [];
  const pos = poQuery.data ?? [];

  async function transitionRow(
    po: PurchaseOrder,
    action: "approve" | "order" | "confirm" | "cancel",
    payload: PurchaseOrderDecision = {},
    idempotencyKey: string = crypto.randomUUID(),
  ) {
    if (transitionLock.current || actionsDisabled) return;
    transitionLock.current = true;
    setTransitionError(null);
    setDecisionError(null);
    try {
      await transitionPo({
        id: po.id,
        action,
        version: po.version,
        ...payload,
        idempotencyKey,
      }).unwrap();
      setDecision(null);
    } catch (error) {
      const parsed = parseApiError(error);
      if (parsed.status === 409 || action === "approve" || action === "order") {
        setTransitionError(`${po.po_number}: ${parsed.message}`);
        setDecision(null);
      } else {
        setDecisionError(parsed.message);
      }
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
              { value: "IN_TRANSIT", label: "In Transit" },
              { value: "PARTIALLY_RECEIVED", label: "Partially Received" },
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
            <PurchaseOrdersTable
              rows={pos}
              skus={skus}
              locations={locs}
              canManage={isPlanner}
              disabled={actionsDisabled}
              onAction={(order, action) => {
                if (action === "confirm" || action === "cancel") openDecision(order, action);
                else void transitionRow(order, action);
              }}
            />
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

      {poOpen && (
        <CreatePurchaseOrderDialog skus={skus} locations={locs} onClose={() => setPoOpen(false)} />
      )}
      {decision && (
        <PurchaseOrderDecisionDialog
          key={`${decision.action}-${decision.order.id}`}
          order={decision.order}
          action={decision.action}
          error={decisionError}
          pending={actionsDisabled}
          skus={skus}
          locations={locs}
          onClose={() => setDecision(null)}
          onSubmit={(payload, key) => transitionRow(decision.order, decision.action, payload, key)}
        />
      )}
    </section>
  );
}
