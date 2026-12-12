import type { AiProposal } from "../../types/api";

export type AiFlowStatus =
  "idle" | "generating" | "preview" | "confirming" | "applied" | "rejected" | "stale" | "error";

export interface AiFlowState {
  status: AiFlowStatus;
  proposal: AiProposal | null;
  selectedIndices: number[];
  errorMessage: string | null;
}

export type AiFlowEvent =
  | { type: "GENERATE_START" }
  | { type: "GENERATE_SUCCESS"; proposal: AiProposal }
  | { type: "GENERATE_ERROR"; message: string }
  | { type: "TOGGLE_ACTION"; index: number }
  | { type: "PREVIEW_SUCCESS"; proposal: AiProposal }
  | { type: "CONFIRM_START" }
  | { type: "CONFIRM_SUCCESS"; proposal: AiProposal }
  | { type: "CONFIRM_STALE" }
  | { type: "CONFIRM_ERROR"; message: string }
  | { type: "REJECT_SUCCESS"; proposal: AiProposal }
  | { type: "REGENERATE" }
  | { type: "RESET" };

export const initialAiFlowState: AiFlowState = {
  status: "idle",
  proposal: null,
  selectedIndices: [],
  errorMessage: null,
};

function defaultSelected(proposal: AiProposal): number[] {
  return proposal.actions.map((a, idx) => (a.applicable ? idx : -1)).filter((idx) => idx >= 0);
}

export function aiFlowReducer(state: AiFlowState, event: AiFlowEvent): AiFlowState {
  switch (event.type) {
    case "GENERATE_START":
      if (
        state.status !== "idle" &&
        state.status !== "error" &&
        state.status !== "applied" &&
        state.status !== "rejected" &&
        state.status !== "stale"
      ) {
        return state;
      }
      return { status: "generating", proposal: null, selectedIndices: [], errorMessage: null };

    case "GENERATE_SUCCESS":
      if (state.status !== "generating") return state;
      return {
        status: "preview",
        proposal: event.proposal,
        selectedIndices: defaultSelected(event.proposal),
        errorMessage: null,
      };

    case "GENERATE_ERROR":
      if (state.status !== "generating" && state.status !== "preview") return state;
      return { ...state, status: "error", errorMessage: event.message };

    case "TOGGLE_ACTION": {
      if (state.status !== "preview") return state;
      const exists = state.selectedIndices.includes(event.index);
      const selectedIndices = exists
        ? state.selectedIndices.filter((i) => i !== event.index)
        : [...state.selectedIndices, event.index].sort((a, b) => a - b);
      return {
        ...state,
        selectedIndices,
        proposal: state.proposal ? { ...state.proposal, preview: [] } : null,
      };
    }

    case "PREVIEW_SUCCESS":
      if (state.status !== "preview") return state;
      return {
        ...state,
        proposal: event.proposal,
        errorMessage: null,
      };

    case "CONFIRM_START":
      if (state.status !== "preview") return state;
      return { ...state, status: "confirming", errorMessage: null };

    case "CONFIRM_SUCCESS":
      if (state.status !== "confirming") return state;
      return { ...state, status: "applied", proposal: event.proposal, errorMessage: null };

    case "CONFIRM_STALE":
      if (state.status !== "confirming") return state;
      return {
        ...state,
        status: "stale",
        errorMessage: "Data changed since the preview. Generate a new preview.",
      };

    case "CONFIRM_ERROR":
      if (state.status !== "confirming") return state;
      return { ...state, status: "error", errorMessage: event.message };

    case "REJECT_SUCCESS":
      if (state.status !== "preview") return state;
      return { ...state, status: "rejected", proposal: event.proposal, errorMessage: null };

    case "REGENERATE":
      if (state.status !== "stale") return state;
      return { ...initialAiFlowState };

    case "RESET":
      return { ...initialAiFlowState };

    default:
      return state;
  }
}
