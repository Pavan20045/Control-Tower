import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { SupplyPage } from "../pages/SupplyPage";
import { renderWithProviders } from "./testUtils";
import type { Role } from "../types/api";

const order = {
  id: 20,
  order_number: "O-4003",
  customer_name: "Hooli",
  priority: "HIGH",
  status: "PARTIALLY_SHIPPED",
  version: 3,
  promised_ship_date: "2026-12-13",
  readiness: "READY_FULL",
  progress: "PARTIALLY_SHIPPED",
  requested_qty: 12,
  ready_qty: 11,
  shipped_qty: 1,
  remaining_qty: 11,
  lines: [
    {
      id: 25,
      sku_id: 7,
      sku_code: "SKU-1007",
      product_name: "Noise-Cancel Headset",
      requested_qty: 12,
      ready_qty: 11,
      remaining_qty: 11,
      shipped_qty: 1,
      warehouse_id: 1,
      warehouse_code: "BOM",
      warehouse_name: "Mumbai",
      promised_ship_date: "2026-12-13",
      warehouses: [{ id: 1, code: "BOM", name: "Mumbai", ready_qty: 11 }],
    },
  ],
};
const dispatch = {
  id: 6,
  order_id: 20,
  order_number: "O-4003",
  customer_name: "Hooli",
  priority: "HIGH",
  progress: "PARTIALLY_SHIPPED",
  line_id: 25,
  sku_code: "SKU-1007",
  product_name: "Noise-Cancel Headset",
  warehouse_id: 1,
  warehouse_code: "BOM",
  warehouse_name: "Mumbai",
  qty: 1,
  shipped_at: "2026-12-13T03:31:56",
  actor: "planner-fixture",
  reason: "Requested partial dispatch",
  action_type: "ACTION_SPLIT_SHIPMENT",
  shipment_type: "PARTIAL",
};

function setup(role: Role) {
  const allCalls: URL[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: RequestInfo | URL) => {
      const request = new URL(input instanceof Request ? input.url : String(input));
      allCalls.push(request);
      if (request.pathname.endsWith("/outbound/shipments")) {
        return Response.json({ shipments: [dispatch], page_size: 50, page: 1, total: 1 });
      }
      if (request.pathname.endsWith("/outbound")) {
        return Response.json({
          orders: [order],
          page_size: 50,
          page: 1,
          total: 1,
          summary: {
            ready_full: 1,
            ready_partial: 0,
            partially_shipped: 1,
            shipped: 0,
            total_ready_qty: 11,
          },
        });
      }
      return Response.json([]);
    }),
  );
  renderWithProviders(<SupplyPage />, { route: "/supply?tab=outbound", role });
  return allCalls;
}

function lastRequest(calls: URL[], endpoint: string) {
  return calls.filter((url) => url.pathname.endsWith(endpoint)).at(-1)?.searchParams;
}

describe("Outbound Management", () => {
  afterEach(() => vi.unstubAllGlobals());

  it("shows readiness separately from progress and opens the selected order history", async () => {
    const calls = setup("planner");
    const table = await screen.findByRole("table", { name: "Outbound order queue" });
    const row = within(table).getByRole("row", { name: /O-4003/ });
    expect(within(row).getByText("Fully Ready")).toBeInTheDocument();
    expect(within(row).getByText("Partially Shipped")).toBeInTheDocument();
    expect(within(row).getByRole("button", { name: "Full Shipment" })).toBeInTheDocument();
    expect(within(row).getByRole("link", { name: "View Order" })).toHaveAttribute(
      "href",
      "/orders/O-4003",
    );
    fireEvent.click(within(row).getByRole("button", { name: "View Shipment History" }));
    expect(await screen.findByText(/Showing shipments for O-4003/)).toBeInTheDocument();
    await waitFor(() =>
      expect(
        calls.some(
          (url) =>
            url.pathname.endsWith("/outbound/shipments") &&
            url.searchParams.get("order_id") === "20",
        ),
      ).toBe(true),
    );
  });

  it("keeps Support history read-only and filters it by IST date", async () => {
    const calls = setup("support");
    const table = await screen.findByRole("table", { name: "Completed outbound shipments" });
    expect(within(table).getByText("Requested partial dispatch")).toBeInTheDocument();
    expect(within(table).getByRole("cell", { name: /IST/ })).toHaveTextContent(/9:01/);
    expect(
      screen.queryByRole("button", {
        name: /^(Full Shipment|Partial Shipment|Release for Fulfillment)$/,
      }),
    ).not.toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("Shipment date from"), {
      target: { value: "2026-12-13" },
    });
    await waitFor(() =>
      expect(
        calls.some(
          (url) =>
            url.pathname.endsWith("/outbound/shipments") &&
            url.searchParams.get("date_from") === "2026-12-13",
        ),
      ).toBe(true),
    );
  });

  it("allows guest queue access without requesting private shipment history", async () => {
    const calls = setup("guest");
    expect(await screen.findByRole("table", { name: "Outbound order queue" })).toBeInTheDocument();
    expect(
      screen.getByText(/Shipment history is available to signed-in reviewers/),
    ).toBeInTheDocument();
    expect(calls.some((url) => url.pathname.endsWith("/outbound/shipments"))).toBe(false);
  });

  it("clears queue filters without clearing the history dates", async () => {
    const calls = setup("support");
    await screen.findByRole("table", { name: "Completed outbound shipments" });
    const queue = within(screen.getByRole("region", { name: "Outbound order filters" }));
    const history = within(screen.getByRole("region", { name: "Shipment history filters" }));
    const search = queue.getByRole("searchbox");
    fireEvent.change(search, { target: { value: "Hooli" } });
    fireEvent.click(queue.getByRole("button", { name: "Dispatch readiness" }));
    fireEvent.click(queue.getByRole("option", { name: "Fully Ready" }));
    const from = history.getByLabelText("Shipment date from");
    fireEvent.change(from, { target: { value: "2026-12-13" } });
    await waitFor(() => {
      expect(lastRequest(calls, "/outbound")?.get("q")).toBe("Hooli");
      expect(lastRequest(calls, "/outbound")?.get("readiness")).toBe("READY_FULL");
      expect(lastRequest(calls, "/outbound/shipments")?.get("date_from")).toBe("2026-12-13");
      expect(lastRequest(calls, "/outbound/shipments")?.has("readiness")).toBe(false);
    });
    fireEvent.click(queue.getByRole("button", { name: "Clear Filters" }));
    expect(search).toHaveValue("");
    expect(from).toHaveValue("2026-12-13");
    await waitFor(() => {
      expect(lastRequest(calls, "/outbound")?.has("q")).toBe(false);
      expect(lastRequest(calls, "/outbound")?.has("readiness")).toBe(false);
      expect(lastRequest(calls, "/outbound/shipments")?.get("date_from")).toBe("2026-12-13");
    });
  });

  it("clears history dates without clearing the shared queue search", async () => {
    const calls = setup("support");
    await screen.findByRole("table", { name: "Completed outbound shipments" });
    const queue = within(screen.getByRole("region", { name: "Outbound order filters" }));
    const history = within(screen.getByRole("region", { name: "Shipment history filters" }));
    const search = queue.getByRole("searchbox");
    fireEvent.change(search, { target: { value: "Hooli" } });
    await waitFor(() => expect(lastRequest(calls, "/outbound/shipments")?.get("q")).toBe("Hooli"));
    const from = history.getByLabelText("Shipment date from");
    fireEvent.change(from, { target: { value: "2026-12-13" } });
    await waitFor(() =>
      expect(lastRequest(calls, "/outbound/shipments")?.get("date_from")).toBe("2026-12-13"),
    );
    fireEvent.click(history.getByRole("button", { name: "Clear Filters" }));
    expect(from).toHaveValue("");
    expect(search).toHaveValue("Hooli");
    await waitFor(() => {
      expect(lastRequest(calls, "/outbound/shipments")?.has("date_from")).toBe(false);
      expect(lastRequest(calls, "/outbound/shipments")?.get("q")).toBe("Hooli");
    });
  });
});
