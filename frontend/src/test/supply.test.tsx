import { act, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { Provider } from "react-redux";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { baseApi } from "../app/baseApi";
import { store } from "../app/store";
import { setVerifiedRole } from "../features/auth/authSlice";
import { AdjustInventoryDialog } from "../features/supply/AdjustInventoryDialog";
import { SupplyPage } from "../pages/SupplyPage";

beforeEach(() => {
  act(() => {
    store.dispatch(baseApi.util.resetApiState());
  });
});

describe("AdjustInventoryDialog", () => {
  it("prevents negative inventory and requires reason", async () => {
    act(() => {
      store.dispatch(setVerifiedRole("planner"));
    });

    render(
      <Provider store={store}>
        <MemoryRouter>
          <AdjustInventoryDialog
            open
            initialBalance={{
              id: 1,
              sku_id: 1,
              location_id: 1,
              on_hand_qty: 5,
              version: 1,
              updated_at: "2026-12-09T00:00:00",
            }}
            onClose={vi.fn()}
            onConflict={vi.fn()}
          />
        </MemoryRouter>
      </Provider>,
    );

    await userEvent.type(screen.getByLabelText("Quantity Delta (+/-)"), "-10");
    await userEvent.type(screen.getByLabelText("Reason"), "Shrinkage");
    await userEvent.click(screen.getByRole("button", { name: "Apply Adjustment" }));
    expect(screen.getByRole("alert")).toHaveTextContent(
      "Adjustment cannot make on-hand inventory negative.",
    );
  });
});

describe("SupplyPage", () => {
  it("switches between On-Hand Inventory and Inbound Receipts tabs and respects support role", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockImplementation(() =>
        Promise.resolve(
          new Response(JSON.stringify([]), {
            status: 200,
            headers: { "Content-Type": "application/json" },
          }),
        ),
      ),
    );

    act(() => {
      store.dispatch(setVerifiedRole("support"));
    });

    render(
      <Provider store={store}>
        <MemoryRouter>
          <SupplyPage />
        </MemoryRouter>
      </Provider>,
    );

    expect(screen.queryByRole("button", { name: "+ Adjust New Balance" })).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole("tab", { name: "Inbound Receipts" }));
    expect(screen.queryByRole("button", { name: "+ New Receipt" })).not.toBeInTheDocument();
  });
});

describe("ReceiptsTab status actions and states", () => {
  it("disables actions for RECEIVED/CANCELED receipts and enables for PLANNED", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockImplementation((input: RequestInfo | URL) => {
        const url =
          typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
        if (url.includes("/receipts")) {
          return Promise.resolve(
            new Response(
              JSON.stringify([
                {
                  id: 1,
                  receipt_code: "R-PLAN",
                  sku_id: 1,
                  location_id: 1,
                  quantity: 10,
                  expected_arrival_time: "2026-12-20T10:00:00",
                  original_expected_arrival_time: "2026-12-20T10:00:00",
                  status: "PLANNED",
                  received_at: null,
                  canceled_at: null,
                  version: 1,
                  created_at: "2026-12-09T00:00:00",
                  updated_at: "2026-12-09T00:00:00",
                },
                {
                  id: 2,
                  receipt_code: "R-RCV",
                  sku_id: 1,
                  location_id: 1,
                  quantity: 5,
                  expected_arrival_time: "2026-12-10T10:00:00",
                  original_expected_arrival_time: "2026-12-10T10:00:00",
                  status: "RECEIVED",
                  received_at: "2026-12-10T10:00:00",
                  canceled_at: null,
                  version: 2,
                  created_at: "2026-12-09T00:00:00",
                  updated_at: "2026-12-10T10:00:00",
                },
              ]),
              { status: 200, headers: { "Content-Type": "application/json" } },
            ),
          );
        }
        return Promise.resolve(
          new Response(JSON.stringify([]), {
            status: 200,
            headers: { "Content-Type": "application/json" },
          }),
        );
      }),
    );

    act(() => {
      store.dispatch(setVerifiedRole("planner"));
    });

    render(
      <Provider store={store}>
        <MemoryRouter>
          <SupplyPage />
        </MemoryRouter>
      </Provider>,
    );

    await userEvent.click(screen.getByRole("tab", { name: "Inbound Receipts" }));
    const editButtons = await screen.findAllByRole("button", { name: "Edit" });
    expect(editButtons[0]).toBeEnabled();
    expect(editButtons[1]).toBeDisabled();
  });

  it("shows error state with Retry button when API fails", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockImplementation(() =>
        Promise.resolve(
          new Response(
            JSON.stringify({
              error: {
                code: "SERVER_ERROR",
                message: "DB unavailable",
                details: null,
                request_id: null,
              },
            }),
            { status: 503, headers: { "Content-Type": "application/json" } },
          ),
        ),
      ),
    );

    render(
      <Provider store={store}>
        <MemoryRouter>
          <SupplyPage />
        </MemoryRouter>
      </Provider>,
    );

    expect(await screen.findByRole("alert")).toHaveTextContent("DB unavailable");
    expect(screen.getByRole("button", { name: "Retry" })).toBeInTheDocument();
  });
});

describe("ReceiptsTab status actions and states", () => {
  it("disables actions for RECEIVED/CANCELED receipts and enables for PLANNED", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockImplementation((input: RequestInfo | URL) => {
        const url =
          typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
        if (url.includes("/receipts")) {
          return Promise.resolve(
            new Response(
              JSON.stringify([
                {
                  id: 1,
                  receipt_code: "R-PLAN",
                  sku_id: 1,
                  location_id: 1,
                  quantity: 10,
                  expected_arrival_time: "2026-12-20T10:00:00",
                  original_expected_arrival_time: "2026-12-20T10:00:00",
                  status: "PLANNED",
                  received_at: null,
                  canceled_at: null,
                  version: 1,
                  created_at: "2026-12-09T00:00:00",
                  updated_at: "2026-12-09T00:00:00",
                },
                {
                  id: 2,
                  receipt_code: "R-RCV",
                  sku_id: 1,
                  location_id: 1,
                  quantity: 5,
                  expected_arrival_time: "2026-12-10T10:00:00",
                  original_expected_arrival_time: "2026-12-10T10:00:00",
                  status: "RECEIVED",
                  received_at: "2026-12-10T10:00:00",
                  canceled_at: null,
                  version: 2,
                  created_at: "2026-12-09T00:00:00",
                  updated_at: "2026-12-10T10:00:00",
                },
              ]),
              { status: 200, headers: { "Content-Type": "application/json" } },
            ),
          );
        }
        return Promise.resolve(
          new Response(JSON.stringify([]), {
            status: 200,
            headers: { "Content-Type": "application/json" },
          }),
        );
      }),
    );

    act(() => {
      store.dispatch(setVerifiedRole("planner"));
    });

    render(
      <Provider store={store}>
        <MemoryRouter>
          <SupplyPage />
        </MemoryRouter>
      </Provider>,
    );

    await userEvent.click(screen.getByRole("tab", { name: "Inbound Receipts" }));
    const editButtons = await screen.findAllByRole("button", { name: "Edit" });
    expect(editButtons[0]).toBeEnabled();
    expect(editButtons[1]).toBeDisabled();
  });

  it("shows error state with Retry button when API fails", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockImplementation(() =>
        Promise.resolve(
          new Response(
            JSON.stringify({
              error: {
                code: "SERVER_ERROR",
                message: "DB unavailable",
                details: null,
                request_id: null,
              },
            }),
            { status: 503, headers: { "Content-Type": "application/json" } },
          ),
        ),
      ),
    );

    render(
      <Provider store={store}>
        <MemoryRouter>
          <SupplyPage />
        </MemoryRouter>
      </Provider>,
    );

    expect(await screen.findByRole("alert")).toHaveTextContent("DB unavailable");
    expect(screen.getByRole("button", { name: "Retry" })).toBeInTheDocument();
  });
});

describe("Receipt links shared by Dashboard, Audit and reports", () => {
  it("opens the exact receipt and allows returning to the full list", async () => {
    const fixture = (id: number, receipt_code: string) => ({
      id,
      receipt_code,
      sku_id: 1,
      location_id: 1,
      quantity: 10,
      status: "PLANNED",
      version: 1,
      expected_arrival_time: "2026-12-20T10:00:00",
    });
    vi.stubGlobal(
      "fetch",
      vi.fn().mockImplementation(async (input: RequestInfo | URL) => {
        const endpoint = input instanceof Request ? input.url : String(input);
        return Response.json(
          endpoint.includes("/receipts") ? [fixture(1, "R-OTHER"), fixture(2, "R-LINKED")] : [],
        );
      }),
    );
    try {
      render(
        <Provider store={store}>
          <MemoryRouter initialEntries={["/supply?tab=receipts&receipt_id=2"]}>
            <SupplyPage />
          </MemoryRouter>
        </Provider>,
      );
      expect(await screen.findByText("R-LINKED", undefined, { timeout: 8000 })).toBeInTheDocument();
      expect(screen.queryByText("R-OTHER")).not.toBeInTheDocument();
      await userEvent.click(screen.getByRole("button", { name: "Show all receipts" }));
      expect(await screen.findByText("R-OTHER")).toBeInTheDocument();
    } finally {
      vi.unstubAllGlobals();
    }
  });
});
