import { act, fireEvent, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { ProcurementPage } from "../pages/ProcurementPage";
import { renderWithProviders } from "./testUtils";

const draft = {
  id: 1,
  po_number: "PO-TEST",
  supplier_id: 1,
  version: 1,
  status: "DRAFT",
  lines: [],
};

function requestURL(input: RequestInfo | URL) {
  return new URL(
    typeof input === "string" ? input : input instanceof URL ? input.href : input.url,
    "http://localhost",
  );
}

describe("Procurement feedback", () => {
  afterEach(() => vi.unstubAllGlobals());

  it("blocks duplicate requests and shows a stale purchase-order conflict", async () => {
    let finish: ((value: Response) => void) | undefined;
    const transition = vi.fn(
      () =>
        new Promise<Response>((resolve) => {
          finish = resolve;
        }),
    );
    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: RequestInfo | URL) => {
        const url = requestURL(input);
        if (url.pathname.endsWith("/purchase-orders/1/approve")) return transition();
        if (url.pathname.endsWith("/purchase-orders")) {
          return Response.json([finish ? { ...draft, version: 2, status: "APPROVED" } : draft]);
        }
        return Response.json([]);
      }),
    );
    renderWithProviders(<ProcurementPage />);
    const approve = await screen.findByRole("button", { name: "Approve" });
    fireEvent.click(approve);
    await waitFor(() => expect(transition).toHaveBeenCalledTimes(1));
    expect(approve).toBeDisabled();
    fireEvent.click(approve);
    await act(async () => {
      finish?.(Response.json({ error: { message: "Stale order" } }, { status: 409 }));
    });
    expect(transition).toHaveBeenCalledTimes(1);
    expect(await screen.findByRole("alert")).toHaveTextContent(/record changed/i);
    expect(await screen.findByRole("button", { name: "Confirm Supplier" })).toBeVisible();
  });

  it("offers retry on a purchase-order listing failure instead of claiming there are no orders", async () => {
    let count = 0;
    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: RequestInfo | URL) => {
        if (!requestURL(input).pathname.endsWith("/purchase-orders")) return Response.json([]);
        count++;
        return count === 1
          ? Response.json({ error: { message: "Could not load orders" } }, { status: 503 })
          : Response.json([draft]);
      }),
    );
    renderWithProviders(<ProcurementPage />);
    expect(await screen.findByRole("alert")).toHaveTextContent("Could not load orders");
    expect(screen.queryByText("No purchase orders found.")).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Retry" }));
    expect(await screen.findByText("PO-TEST")).toBeVisible();
  });
});
