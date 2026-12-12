import { describe, expect, it, vi } from "vitest";
import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { aiFlowReducer, initialAiFlowState } from "../features/ai/aiFlowReducer";
import { AiReviewPage } from "../pages/AiReviewPage";
import { renderWithProviders } from "./testUtils";
import type { AiProposal } from "../types/api";

const sampleProposal: AiProposal = {
  id: 1,
  interaction_id: 10,
  status: "PENDING",
  actions: [
    {
      type: "SPLIT_SHIPMENT",
      receipt_code: null,
      order_number: "ORD-1",
      sku_code: null,
      location_code: null,
      days: null,
      date: null,
      confidence: 0.9,
      explanation: "Split shipment",
      applicable: true,
      reason_unapplicable: null,
    },
  ],
  selected_indices: [0],
  preview: [],
  entity_versions: {},
  created_by: "planner",
  created_at: "2026-01-01T00:00:00Z",
  decided_by: null,
  decided_at: null,
};

describe("aiFlowReducer", () => {
  it("handles valid transitions and ignores invalid events", () => {
    // Invalid in idle
    expect(aiFlowReducer(initialAiFlowState, { type: "CONFIRM_START" })).toEqual(
      initialAiFlowState,
    );

    const s1 = aiFlowReducer(initialAiFlowState, { type: "GENERATE_START" });
    expect(s1.status).toBe("generating");

    const s2 = aiFlowReducer(s1, { type: "GENERATE_SUCCESS", proposal: sampleProposal });
    expect(s2.status).toBe("preview");
    expect(s2.selectedIndices).toEqual([0]);

    const s3 = aiFlowReducer(s2, { type: "TOGGLE_ACTION", index: 0 });
    expect(s3.selectedIndices).toEqual([]);

    const s4 = aiFlowReducer(s3, { type: "CONFIRM_START" });
    expect(s4.status).toBe("confirming");

    const s5 = aiFlowReducer(s4, { type: "CONFIRM_STALE" });
    expect(s5.status).toBe("stale");
    expect(s5.errorMessage).toContain("Data changed since the preview");

    const s6 = aiFlowReducer(s5, { type: "REGENERATE" });
    expect(s6).toEqual(initialAiFlowState);
  });
});

describe("AiReviewPage", () => {
  it("blocks support role", () => {
    renderWithProviders(<AiReviewPage />, { role: "support" });
    expect(screen.getByText("Not available for your role")).toBeInTheDocument();
  });

  it("runs generate -> preview -> confirm happy path", async () => {
    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = input instanceof Request ? input.url : input.toString();
      const method = input instanceof Request ? input.method : init?.method;
      if (url.endsWith("/ai/proposals") && method === "POST") {
        return new Response(JSON.stringify(sampleProposal), { status: 200 });
      }
      if (url.includes("/preview")) {
        return new Response(JSON.stringify(sampleProposal), { status: 200 });
      }
      if (url.includes("/confirm")) {
        return new Response(JSON.stringify({ ...sampleProposal, status: "APPLIED" }), {
          status: 200,
        });
      }
      return new Response("[]", { status: 200 });
    });
    vi.stubGlobal("fetch", fetchMock);

    const user = userEvent.setup();
    renderWithProviders(<AiReviewPage />, { role: "planner" });

    await user.type(screen.getByLabelText(/Planner Note/i), "partial ORD-1");
    await user.click(screen.getByRole("button", { name: /Generate Proposal/i }));

    await waitFor(() => expect(screen.getByText(/Proposal #1/i)).toBeInTheDocument());
    await user.click(screen.getByRole("button", { name: /^Preview$/i }));
    await user.click(screen.getByRole("button", { name: /^Confirm$/i }));

    await waitFor(() => expect(screen.getByText(/Proposal #1 applied/i)).toBeInTheDocument());
    vi.unstubAllGlobals();
  });

  it("stale preview response does not restore deselected action or enable Confirm", async () => {
    let resolvePreview!: (res: Response) => void;
    const twoActionProposal = {
      ...sampleProposal,
      actions: [
        { ...sampleProposal.actions[0], receipt_code: "R-101", order_number: null },
        { ...sampleProposal.actions[0], receipt_code: "R-102", order_number: null },
      ],
      selected_indices: [0, 1],
    };

    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = input instanceof Request ? input.url : input.toString();
      const method = input instanceof Request ? input.method : init?.method;
      if (url.endsWith("/ai/proposals") && method === "POST") {
        return new Response(JSON.stringify(twoActionProposal), { status: 200 });
      }
      if (url.includes("/preview")) {
        return new Promise<Response>((resolve) => {
          resolvePreview = resolve;
        });
      }
      return new Response("[]", { status: 200 });
    });
    vi.stubGlobal("fetch", fetchMock);

    const user = userEvent.setup();
    renderWithProviders(<AiReviewPage />, { role: "planner" });

    await user.type(screen.getByLabelText(/Planner Note/i), "Delay R-101 and R-102");
    await user.click(screen.getByRole("button", { name: /Generate Proposal/i }));
    await waitFor(() => expect(screen.getByText(/Proposal #1/i)).toBeInTheDocument());

    await user.click(screen.getByRole("button", { name: /^Preview$/i }));
    const checkboxes = screen.getAllByRole("checkbox");
    await user.click(checkboxes[0]);

    resolvePreview(new Response(JSON.stringify(twoActionProposal), { status: 200 }));
    await waitFor(() => {
      expect(screen.getAllByRole("checkbox")[0]).not.toBeChecked();
      expect(screen.getByRole("button", { name: /^Confirm$/i })).toBeDisabled();
    });
    vi.unstubAllGlobals();
  });
});

describe("aiFlowReducer preview error handling", () => {
  it("transitions to error state on GENERATE_ERROR when in preview state", () => {
    const previewState = aiFlowReducer(
      aiFlowReducer(initialAiFlowState, { type: "GENERATE_START" }),
      { type: "GENERATE_SUCCESS", proposal: sampleProposal },
    );
    expect(previewState.status).toBe("preview");
    const errState = aiFlowReducer(previewState, {
      type: "GENERATE_ERROR",
      message: "Preview failed",
    });
    expect(errState.status).toBe("error");
    expect(errState.errorMessage).toBe("Preview failed");
  });
});
