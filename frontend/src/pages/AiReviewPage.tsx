import { useReducer, useState } from "react";
import { useSelector } from "react-redux";
import { selectRole } from "../features/auth/authSlice";
import {
  useConfirmProposalMutation,
  useCreateProposalMutation,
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
  const [state, dispatch] = useReducer(aiFlowReducer, initialAiFlowState);

  const [genKey, setGenKey] = useState(() => crypto.randomUUID());
  const [prevKey, setPrevKey] = useState(() => crypto.randomUUID());
  const [confKey, setConfKey] = useState(() => crypto.randomUUID());
  const [rejKey, setRejKey] = useState(() => crypto.randomUUID());

  const proposalsQuery = useGetProposalsQuery(undefined, { skip: role !== "planner" });
  const [createProposal] = useCreateProposalMutation();
  const [previewProposal] = usePreviewProposalMutation();
  const [confirmProposal] = useConfirmProposalMutation();
  const [rejectProposal] = useRejectProposalMutation();

  if (role !== "planner") {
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
    dispatch({ type: "GENERATE_START" });
    try {
      const proposal = await createProposal({
        note: trimmedNote,
        idempotencyKey: genKey,
      }).unwrap();
      setGenKey(crypto.randomUUID());
      dispatch({ type: "GENERATE_SUCCESS", proposal });
    } catch (err) {
      dispatch({ type: "GENERATE_ERROR", message: formatAiError(err) });
    }
  }

  async function handlePreview() {
    if (!state.proposal) return;
    try {
      const updated = await previewProposal({
        id: state.proposal.id,
        action_indices: state.selectedIndices,
        idempotencyKey: prevKey,
      }).unwrap();
      setPrevKey(crypto.randomUUID());
      dispatch({ type: "PREVIEW_SUCCESS", proposal: updated });
    } catch (err) {
      dispatch({ type: "GENERATE_ERROR", message: formatAiError(err) });
    }
  }

  async function handleConfirm() {
    if (!state.proposal) return;
    dispatch({ type: "CONFIRM_START" });
    try {
      const updated = await confirmProposal({
        id: state.proposal.id,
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

  const previewColumns: Column<AiProposalPreviewItem>[] = [
    { key: "line", header: "Line", render: (r) => `Line #${r.line_id}` },
    {
      key: "before",
      header: "Before",
      render: (r) =>
        r.before
          ? `Loc ${r.before.location_id ?? "—"}, Alloc ${r.before.allocated_qty}, BO ${r.before.backordered_qty}, ${typeof r.before.promised_ship_date === "string" ? formatDateOnly(r.before.promised_ship_date) : "—"}`
          : "—",
    },
    {
      key: "after",
      header: "After",
      render: (r) =>
        r.after
          ? `Loc ${r.after.location_id ?? "—"}, Alloc ${r.after.allocated_qty}, BO ${r.after.backordered_qty}, ${typeof r.after.promised_ship_date === "string" ? formatDateOnly(r.after.promised_ship_date) : "—"}`
          : "—",
    },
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
    <section>
      <h1>AI Review</h1>
      <form onSubmit={handleGenerate} style={{ marginBottom: "1.5rem" }}>
        <FormField
          label={`Planner Note (${note.length}/2000)`}
          id="ai-note-input"
          error={noteError}
        >
          <textarea
            id="ai-note-input"
            rows={4}
            maxLength={2000}
            value={note}
            onChange={(e) => {
              setNote(e.target.value);
              setGenKey(crypto.randomUUID());
            }}
            onBlur={() => setNoteTouched(true)}
            style={{ width: "100%" }}
          />
        </FormField>
        <div style={{ marginTop: "0.75rem", display: "flex", gap: "0.5rem" }}>
          <button type="submit" disabled={state.status === "generating"}>
            {state.status === "generating" ? "Generating..." : "Generate Proposal"}
          </button>
          {state.status !== "idle" && (
            <button type="button" onClick={() => dispatch({ type: "RESET" })}>
              Clear
            </button>
          )}
        </div>
      </form>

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
          <ul style={{ listStyle: "none", padding: 0 }}>
            {state.proposal.actions.map((act: AiProposalAction, idx: number) => (
              <li key={idx} style={{ marginBottom: "0.5rem" }}>
                <label style={{ display: "flex", gap: "0.5rem", alignItems: "flex-start" }}>
                  <input
                    type="checkbox"
                    disabled={!act.applicable || state.status === "confirming"}
                    checked={state.selectedIndices.includes(idx)}
                    onChange={() => dispatch({ type: "TOGGLE_ACTION", index: idx })}
                  />
                  <span>
                    <strong>{act.type}</strong>{" "}
                    {act.order_number ? `Order ${act.order_number} ` : ""}
                    {act.receipt_code ? `Receipt ${act.receipt_code} ` : ""}
                    {act.location_code ? `→ ${act.location_code} ` : ""}
                    (conf {Math.round(act.confidence * 100)}%): {act.explanation}
                    {!act.applicable && <span> — Not applicable</span>}
                  </span>
                </label>
              </li>
            ))}
          </ul>

          <div style={{ display: "flex", gap: "0.5rem", marginBottom: "1rem" }}>
            <button
              type="button"
              onClick={handlePreview}
              disabled={state.status === "confirming" || state.selectedIndices.length === 0}
            >
              Preview
            </button>
            <button
              type="button"
              onClick={handleConfirm}
              disabled={state.status === "confirming" || state.selectedIndices.length === 0}
            >
              {state.status === "confirming" ? "Confirming..." : "Confirm"}
            </button>
            <button
              type="button"
              onClick={handleReject}
              disabled={state.status === "confirming"}
            >
              Reject
            </button>
          </div>

          {state.proposal.preview.length > 0 && (
            <DataTable<AiProposalPreviewItem>
              columns={previewColumns}
              rows={state.proposal.preview}
              getRowKey={(r) => r.line_id}
            />
          )}
        </div>
      )}

      <h2>Past Proposals</h2>
      <ViewState state={proposalsState} />
    </section>
  );
}
