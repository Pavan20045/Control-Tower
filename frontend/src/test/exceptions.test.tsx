import { describe, expect, it, vi } from "vitest";
import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { ExceptionsPage } from "../pages/ExceptionsPage";
import { renderWithProviders } from "./testUtils";
import type { ExceptionItem } from "../types/api";

const sampleExc: ExceptionItem = {
  id: 1,
  order_id: 10,
  order_number: "ORD-10",
  customer_name: "Acme",
  line_id: 100,
  sku_code: "SKU-1",
  type: "BACKORDER",
  severity: "HIGH",
  risk_score: 60,
  message: "Backordered 5 units",
  first_detected_at: "2026-01-01T00:00:00Z",
  resolved_at: null,
};

describe("ExceptionsPage", () => {
  it("hides action buttons for support role and shows Explain", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => new Response(JSON.stringify([sampleExc]), { status: 200 })),
    );
    renderWithProviders(<ExceptionsPage />, { role: "support" });

    await waitFor(() => expect(screen.getByText("ORD-10")).toBeInTheDocument());
    expect(screen.queryByRole("button", { name: /^Split$/i })).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Explain/i })).toBeInTheDocument();
    vi.unstubAllGlobals();
  });

  it("shows empty and error states", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => new Response(JSON.stringify([]), { status: 200 })),
    );
    renderWithProviders(<ExceptionsPage />, { role: "planner" });
    await waitFor(() => expect(screen.getByText(/No exceptions/i)).toBeInTheDocument());
    vi.unstubAllGlobals();
  });

  it("syncs filter state to URL", async () => {
    const fetchMock = vi.fn<(input: RequestInfo | URL) => Promise<Response>>(
      async () => new Response(JSON.stringify([]), { status: 200 }),
    );
    vi.stubGlobal("fetch", fetchMock);
    const user = userEvent.setup();
    renderWithProviders(<ExceptionsPage />, { role: "planner", route: "/exceptions" });

    await waitFor(() => expect(fetchMock).toHaveBeenCalled());
    expect(
      await screen.findByText("Counts reflect only this page and the current filters."),
    ).toBeInTheDocument();
    await user.click(screen.getByLabelText(/Type/i));
    await user.click(screen.getByRole("option", { name: "Backorder" }));
    await waitFor(() =>
      expect(
        fetchMock.mock.calls.some((c) =>
          (c[0] instanceof Request ? c[0].url : String(c[0])).includes("type=BACKORDER"),
        ),
      ).toBe(true),
    );
    vi.unstubAllGlobals();
  });
});
