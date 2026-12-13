import { SignInNotice } from "../features/auth/ReviewerAccess";
import { useReducer, useRef, useState } from "react";
import { useSelector } from "react-redux";
import { Link } from "react-router-dom";
import { orderDetailPath } from "../features/orders/orderPaths";
import { hasPlannerAccess, selectRole } from "../features/auth/authSlice";
import {
  useConfirmProposalMutation,
  useCreateProposalMutation,
  useGenerateShortageInsightsMutation,
  useGetProposalsQuery,
  usePreviewProposalMutation,
  useRejectProposalMutation,
} from "../features/ai/aiApi";
import { aiFlowReducer, initialAiFlowState } from "../features/ai/aiFlowReducer";
import { DataTable, type Column } from "../components/DataTable";
import { FormField } from "../components/FormField";
import { ViewState } from "../components/ViewState";
import type { AiProposal, AiProposalAction, AiProposalPreviewItem } from "../types/api";
import { parseApiError } from "../utils/errors";
import { formatDateOnly, formatDateTime } from "../utils/format";
import styles from "./AiReviewPage.module.css";

const ACTION_TITLES: Record<string, string> = {
  DELAY_RECEIPT: "Delay Inbound Receipt",
  EXPEDITE_RECEIPT: "Expedite Inbound Receipt",
  REASSIGN_LOCATION: "Reassign Fulfillment Location",
  SPLIT_SHIPMENT: "Partial / Split Shipment",
  OVERRIDE_PROMISED_DATE: "Override Promised Date",
};

function formatAiError(err: unknown): string {
  const parsed = parseApiError(err);
  if (parsed.status === 429) {
    return "Rate limit reached. Please wait a moment and try again.";
  }
  if (parsed.status === 502) {
    return "AI returned invalid output. Please try rephrasing your note.";
  }
  if (parsed.status === 503) {
    return "AI service is currently unavailable. Please try again later.";
  }
  return parsed.message;
}

export function AiReviewPage() {
  const role = useSelector(selectRole);
  const [note, setNote] = useState("");
  const [noteTouched, setNoteTouched] = useState(false);
  const [hasPreviewed, setHasPreviewed] = useState(false);
  const [state, dispatch] = useReducer(aiFlowReducer, initialAiFlowState);
  const previewSeqRef = useRef(0);
  const latestSelectedRef = useRef<number[]>(state.selectedIndices);
  latestSelectedRef.current = state.selectedIndices;
  const latestProposalIdRef = useRef<number | null>(state.proposal?.id ?? null);
  latestProposalIdRef.current = state.proposal?.id ?? null;

  const [genKey, setGenKey] = useState(() => crypto.randomUUID());
  const [prevKey, setPrevKey] = useState(() => crypto.randomUUID());
  const [confKey, setConfKey] = useState(() => crypto.randomUUID());
  const [rejKey, setRejKey] = useState(() => crypto.randomUUID());

  const proposalsQuery = useGetProposalsQuery(undefined, { skip: !hasPlannerAccess(role) });
  const [createProposal] = useCreateProposalMutation();
  const [previewProposal] = usePreviewProposalMutation();
  const [confirmProposal] = useConfirmProposalMutation();
  const [rejectProposal] = useRejectProposalMutation();
  const [
    generateInsights,
    {
      data: insightsData,
      isLoading: loadingInsights,
      isError: insightsError,
      error: insightsErrObj,
    },
  ] = useGenerateShortageInsightsMutation();

  if (role === "guest") {
    return (
      <section className={styles.page}>
        <header className={styles.hero}>
          <div className={styles.eyebrow}>DEEPFABRIC INTELLIGENCE</div>
          <h1>AI Planning Studio</h1>
          <p>
            Preview planning proposals, explain exceptions, draft customer updates, and analyze SKU
            shortages.
          </p>
        </header>
        <SignInNotice>Sign in to use AI. Planning proposals require Planner access.</SignInNotice>
        <ul>
          <li>Planner Note → Preview → Confirm</li>
          <li>Exception Summary</li>
          <li>Customer Communication Draft</li>
          <li>SKU Shortage Insights</li>
        </ul>
      </section>
    );
  }

  if (!hasPlannerAccess(role)) {
    return (
      <section>
        <h1>AI Review</h1>
        <p role="alert">Not available for your role</p>
      </section>
    );
  }

  const trimmedNote = note.trim();
  const noteError =
    noteTouched && (trimmedNote.length < 1 || trimmedNote.length > 2000)
      ? "Note must be between 1 and 2000 characters."
      : undefined;

  async function handleGenerate(e: React.FormEvent) {
    e.preventDefault();
    setNoteTouched(true);
    if (trimmedNote.length < 1 || trimmedNote.length > 2000) return;
    previewSeqRef.current += 1;
    setPrevKey(crypto.randomUUID());
    setHasPreviewed(false);
    dispatch({ type: "GENERATE_START" });
    try {
      const proposal = await createProposal({
        note: trimmedNote,
        idempotencyKey: genKey,
      }).unwrap();
      setGenKey(crypto.randomUUID());
      setHasPreviewed(false);
      dispatch({ type: "GENERATE_SUCCESS", proposal });
    } catch (err) {
      dispatch({ type: "GENERATE_ERROR", message: formatAiError(err) });
    }
  }

  async function handlePreview() {
    if (!state.proposal) return;
    const reqSeq = ++previewSeqRef.current;
    const reqProposalId = state.proposal.id;
    const reqIndices = [...state.selectedIndices];
    try {
      const updated = await previewProposal({
        id: reqProposalId,
        action_indices: reqIndices,
        idempotencyKey: prevKey,
      }).unwrap();
      if (
        reqSeq !== previewSeqRef.current ||
        reqProposalId !== latestProposalIdRef.current ||
        JSON.stringify(reqIndices) !== JSON.stringify(latestSelectedRef.current)
      ) {
        return;
      }
      setPrevKey(crypto.randomUUID());
      setHasPreviewed(true);
      dispatch({ type: "PREVIEW_SUCCESS", proposal: updated });
    } catch (err) {
      if (reqSeq !== previewSeqRef.current || reqProposalId !== latestProposalIdRef.current) return;
      dispatch({ type: "GENERATE_ERROR", message: formatAiError(err) });
    }
  }

  async function handleConfirm() {
    if (!state.proposal) return;
    dispatch({ type: "CONFIRM_START" });
    try {
      const updated = await confirmProposal({
        id: state.proposal.id,
        action_indices: state.selectedIndices,
        preview_hash: state.proposal.preview_hash ?? "",
        idempotencyKey: confKey,
      }).unwrap();
      setConfKey(crypto.randomUUID());
      dispatch({ type: "CONFIRM_SUCCESS", proposal: updated });
    } catch (err) {
      const parsed = parseApiError(err);
      if (parsed.status === 409) {
        dispatch({ type: "CONFIRM_STALE" });
      } else {
        dispatch({ type: "CONFIRM_ERROR", message: formatAiError(err) });
      }
    }
  }

  async function handleReject() {
    if (!state.proposal) return;
    try {
      const updated = await rejectProposal({
        id: state.proposal.id,
        idempotencyKey: rejKey,
      }).unwrap();
      setRejKey(crypto.randomUUID());
      dispatch({ type: "REJECT_SUCCESS", proposal: updated });
    } catch (err) {
      dispatch({ type: "CONFIRM_ERROR", message: formatAiError(err) });
    }
  }

  const pastColumns: Column<AiProposal>[] = [
    { key: "id", header: "ID", render: (p) => `#${p.id}` },
    { key: "status", header: "Status", render: (p) => p.status },
    { key: "actions", header: "Actions", render: (p) => String(p.actions.length) },
    { key: "created_by", header: "By", render: (p) => p.created_by },
    { key: "created_at", header: "Created", render: (p) => formatDateTime(p.created_at) },
  ];

  const formatSnap = (snap: Record<string, unknown> | null | undefined) => {
    if (!snap) return "—";
    const loc = snap.location_id ?? "—";
    const alloc = snap.allocated ?? snap.allocated_qty;
    const bo = snap.backordered ?? snap.backordered_qty;
    const allocStr = typeof alloc === "number" ? String(alloc) : "Not available";
    const boStr = typeof bo === "number" ? String(bo) : "Not available";
    const rawDate = snap.promised_date ?? snap.promised_ship_date;
    const dateStr = typeof rawDate === "string" ? formatDateOnly(rawDate) : "Not available";
    return `Loc ${String(loc)}, Alloc ${allocStr}, BO ${boStr}, ${dateStr}`;
  };

  const previewColumns: Column<AiProposalPreviewItem>[] = [
    { key: "line", header: "Line", render: (r) => `Line #${r.line_id}` },
    { key: "before", header: "Before", render: (r) => formatSnap(r.before) },
    { key: "after", header: "After", render: (r) => formatSnap(r.after) },
  ];

  const proposals = proposalsQuery.data ?? [];
  const proposalsState = proposalsQuery.isLoading
    ? ({ status: "loading" } as const)
    : proposalsQuery.isError
      ? ({
          status: "error",
          message: parseApiError(proposalsQuery.error).message,
          onRetry: proposalsQuery.refetch,
        } as const)
      : proposals.length === 0
        ? ({ status: "empty", title: "No proposals yet." } as const)
        : ({
            status: "ready",
            children: (
              <DataTable<AiProposal>
                columns={pastColumns}
                rows={proposals}
                getRowKey={(r) => r.id}
              />
            ),
          } as const);

  return (
    <section className={styles.page}>
      <header className={styles.hero}>
        <div className={styles.eyebrow}>DEEPFABRIC INTELLIGENCE</div>
        <h1 className={styles.title}>AI Planning Studio</h1>
        <p className={styles.subtitle}>
          From natural language to operational decisions. Powered by AI. Controlled by you.
        </p>
      </header>

      <div className={styles.stepper} aria-label="Workflow steps">
        <span
          className={`${styles.stepItem} ${
            state.status === "idle" || state.status === "generating"
              ? styles.stepActive
              : styles.stepDone
          }`}
        >
          1. Generate
        </span>
        <span className={styles.stepLine} />
        <span
          className={`${styles.stepItem} ${
            state.status === "preview"
              ? styles.stepActive
              : state.status === "applied" || state.status === "confirming"
                ? styles.stepDone
                : ""
          }`}
        >
          2. Review
        </span>
        <span className={styles.stepLine} />
        <span
          className={`${styles.stepItem} ${
            state.proposal?.preview
              ? state.status === "applied"
                ? styles.stepDone
                : styles.stepActive
              : ""
          }`}
        >
          3. Preview
        </span>
        <span className={styles.stepLine} />
        <span className={`${styles.stepItem} ${state.status === "applied" ? styles.stepDone : ""}`}>
          4. Confirm
        </span>
      </div>

      <form onSubmit={handleGenerate} className={styles.inputCard}>
        <div className={styles.inputHeader}>What would you like to change?</div>
        <div className={styles.inputSub}>
          Describe an inventory, receipt or order-related operation in your own words.
        </div>
        <FormField
          label={`Planner Note (${note.length}/2000)`}
          id="ai-note-input"
          error={noteError}
        >
          <textarea
            id="ai-note-input"
            className={styles.textarea}
            rows={4}
            maxLength={2000}
            placeholder="For example, delay receipt R-102 by 3 days and arrange a partial shipment for order O-2001..."
            value={note}
            onChange={(e) => {
              setNote(e.target.value);
              setGenKey(crypto.randomUUID());
            }}
            onBlur={() => setNoteTouched(true)}
            style={{ width: "100%" }}
          />
        </FormField>
        <div className={styles.inputFooter}>
          <span className={styles.charCount}>{note.length}/2000 characters</span>
          <div className={styles.inputBtns}>
            {(note.length > 0 || state.status !== "idle") && (
              <button
                type="button"
                className={styles.clearBtn}
                onClick={() => {
                  setNote("");
                  setNoteTouched(false);
                  dispatch({ type: "RESET" });
                }}
              >
                Clear
              </button>
            )}
            <button
              type="submit"
              className={styles.generateBtn}
              disabled={state.status === "generating"}
            >
              {state.status === "generating" ? "Generating..." : "✦ Generate Proposal"}
            </button>
          </div>
        </div>
      </form>

      <div>
        <div style={{ fontSize: "0.86rem", fontWeight: 600, marginBottom: "0.5rem" }}>
          Try a planning instruction
        </div>
        <div className={styles.exampleGrid}>
          {[
            {
              title: "Delay a receipt",
              sub: "Update incoming supply",
              prompt: "Delay receipt R-102 by 3 days",
            },
            {
              title: "Expedite supply",
              sub: "Improve fulfillment dates",
              prompt: "Expedite receipt R-101 by 2 days",
            },
            {
              title: "Reassign an order",
              sub: "Explore alternative warehouses",
              prompt: "Move order O-5002 to BOM",
            },
            {
              title: "Partial shipment",
              sub: "Fulfill available quantities",
              prompt: "Arrange a partial shipment for order O-2001",
            },
          ].map((ex) => (
            <button
              key={ex.title}
              type="button"
              className={styles.exampleCard}
              onClick={() => {
                setNote(ex.prompt);
                setGenKey(crypto.randomUUID());
              }}
            >
              <div className={styles.exampleTitle}>{ex.title}</div>
              <div className={styles.exampleSub}>{ex.sub}</div>
            </button>
          ))}
        </div>
      </div>

      {state.errorMessage && (
        <div role="alert" style={{ marginBottom: "1rem", color: "var(--color-danger, #b91c1c)" }}>
          <p>{state.errorMessage}</p>
          {state.status === "stale" && (
            <button type="button" onClick={() => dispatch({ type: "REGENERATE" })}>
              Regenerate Proposal
            </button>
          )}
        </div>
      )}

      {state.status === "applied" && state.proposal && (
        <p role="status">Proposal #{state.proposal.id} applied.</p>
      )}
      {state.status === "rejected" && state.proposal && (
        <p role="status">Proposal #{state.proposal.id} rejected.</p>
      )}

      {state.proposal && (state.status === "preview" || state.status === "confirming") && (
        <div style={{ marginBottom: "1.5rem" }}>
          <h2>Proposal #{state.proposal.id}</h2>
          <div style={{ marginBottom: "0.75rem" }}>
            {state.proposal.actions.map((act: AiProposalAction, idx: number) => (
              <div key={idx} className={styles.actionCard}>
                <label className={styles.actionHeader}>
                  <span style={{ display: "flex", gap: "0.6rem", alignItems: "flex-start" }}>
                    <input
                      type="checkbox"
                      disabled={!act.applicable || state.status === "confirming"}
                      checked={state.selectedIndices.includes(idx)}
                      onChange={() => {
                        previewSeqRef.current += 1;
                        setPrevKey(crypto.randomUUID());
                        setHasPreviewed(false);
                        dispatch({ type: "TOGGLE_ACTION", index: idx });
                      }}
                    />
                    <span>
                      <div className={styles.actionTitle}>
                        {ACTION_TITLES[act.type] ?? act.type}
                      </div>
                      <div className={styles.actionReason}>
                        {act.order_number && (
                          <>
                            <Link to={orderDetailPath(act.order_number)}>
                              Order {act.order_number}
                            </Link>
                            {" · "}
                          </>
                        )}
                        {act.receipt_code ? `Receipt ${act.receipt_code} · ` : ""}
                        {act.location_code ? `Location ${act.location_code} · ` : ""}
                        {Math.round(act.confidence * 100)}% confidence
                      </div>
                      <div style={{ fontSize: "0.9rem", marginTop: "0.35rem" }}>
                        {act.explanation}
                      </div>
                      {!act.applicable && (
                        <div
                          style={{
                            fontSize: "0.85rem",
                            color: "var(--color-danger)",
                            marginTop: "0.25rem",
                          }}
                        >
                          Not applicable
                          {act.reason_unapplicable ? `: ${act.reason_unapplicable}` : ""}
                        </div>
                      )}
                    </span>
                  </span>
                </label>
              </div>
            ))}
          </div>

          <div style={{ display: "flex", gap: "0.6rem", flexWrap: "wrap", marginBottom: "1rem" }}>
            <button
              type="button"
              className={styles.generateBtn}
              onClick={handlePreview}
              disabled={state.status === "confirming" || state.selectedIndices.length === 0}
            >
              Preview
            </button>
            <button
              type="button"
              className={styles.generateBtn}
              onClick={handleConfirm}
              disabled={
                state.status === "confirming" || state.selectedIndices.length === 0 || !hasPreviewed
              }
            >
              {state.status === "confirming" ? "Confirming..." : "Confirm"}
            </button>
            <button
              type="button"
              className={styles.clearBtn}
              onClick={handleReject}
              disabled={state.status === "confirming"}
            >
              Reject
            </button>
          </div>

          {state.proposal.preview && state.proposal.preview.length > 0 && (
            <div className={styles.previewCard}>
              <h3 style={{ margin: "0 0 0.75rem" }}>Operational Impact Preview</h3>
              <DataTable<AiProposalPreviewItem>
                columns={previewColumns}
                rows={state.proposal.preview}
                getRowKey={(r) => r.line_id}
              />
            </div>
          )}
        </div>
      )}

      <h2>Past Proposals</h2>
      <ViewState state={proposalsState} />

      <div style={{ marginTop: "2rem" }}>
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
          <h2>Shortage Insights (Advisory Only)</h2>
          <button type="button" disabled={loadingInsights} onClick={() => generateInsights()}>
            {loadingInsights ? "Analyzing..." : "Generate Shortage Insights"}
          </button>
        </div>
        {loadingInsights && (
          <p style={{ color: "var(--text-muted)", marginTop: "0.5rem" }}>
            Analyzing SKU shortages...
          </p>
        )}
        {insightsError && (
          <div
            role="alert"
            style={{
              color: "var(--color-danger)",
              marginTop: "0.5rem",
              display: "flex",
              gap: "0.75rem",
              alignItems: "center",
            }}
          >
            <span>{parseApiError(insightsErrObj).message}</span>
            <button type="button" onClick={() => generateInsights()}>
              Retry
            </button>
          </div>
        )}
        {insightsData && insightsData.insights.length === 0 && (
          <p style={{ color: "var(--text-muted)" }}>No active SKU shortages detected.</p>
        )}
        {insightsData && insightsData.insights.length > 0 && (
          <div style={{ display: "grid", gap: "0.75rem", marginTop: "0.75rem" }}>
            {insightsData.insights.map((ins) => (
              <div
                key={ins.sku_id}
                style={{
                  border: "1px solid var(--border-default)",
                  borderRadius: 10,
                  padding: "0.9rem 1rem",
                  background: "var(--bg-surface)",
                }}
              >
                <div style={{ display: "flex", justifyContent: "space-between", fontWeight: 600 }}>
                  <span>
                    {ins.sku_name} ({ins.sku_code})
                  </span>
                  <span>
                    {ins.risk_level} — Shortage: {ins.shortage_qty}
                    {ins.projected_shortage_date ? ` (by ${ins.projected_shortage_date})` : ""}
                  </span>
                </div>
                <p
                  style={{ margin: "0.35rem 0", fontSize: "0.875rem", color: "var(--text-muted)" }}
                >
                  Causes: {ins.causes.join(", ")} | Orders: {ins.affected_orders.join(", ") || "—"}
                  {ins.affected_warehouses.length > 0
                    ? ` | Warehouses: ${ins.affected_warehouses.join(", ")}`
                    : ""}
                </p>
                <ul style={{ margin: "0.35rem 0 0", paddingLeft: "1.2rem", fontSize: "0.875rem" }}>
                  {ins.recommended_actions.map((act, idx) => (
                    <li key={idx}>{act}</li>
                  ))}
                </ul>
              </div>
            ))}
          </div>
        )}
      </div>
    </section>
  );
}
