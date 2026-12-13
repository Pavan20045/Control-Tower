import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import { Route, Routes, useLocation } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { OrderDetail, Role } from "../types/api";
import { AppShell } from "../components/AppShell";
import { orderDetailPath, readOrderReference } from "../features/orders/orderPaths";
import { OrderDetailPage } from "../pages/OrderDetailPage";
import { renderWithProviders } from "./testUtils";

const order = {
  id: 20,
  order_number: "O-4003",
  version: 1,
  status: "DRAFT",
  priority: "MED",
  customer_name: "Navigation Demo",
  created_at: "2026-12-12T01:00:00",
  updated_at: "2026-12-12T01:00:00",
  lines: [],
};

function CurrentLocation() {
  const location = useLocation();
  return <output aria-label="Current URL">{location.pathname + location.search}</output>;
}

function renderDetail(route: string, role: Role = "guest") {
  renderWithProviders(
    <AppShell>
      <CurrentLocation />
      <Routes>
        <Route path="/orders/:orderReference" element={<OrderDetailPage />} />
      </Routes>
    </AppShell>,
    { route, role },
  );
}

describe("Order navigation", () => {
  beforeEach(() => {
    vi.stubGlobal("localStorage", { getItem: vi.fn(() => null), setItem: vi.fn() });
    vi.stubGlobal(
      "fetch",
      vi.fn((input: RequestInfo | URL) => {
        const endpoint = new URL(
          typeof input === "string" ? input : input instanceof URL ? input.href : input.url,
        );
        const number = endpoint.searchParams.get("number");
        if (
          endpoint.pathname.endsWith("/orders/20") ||
          (endpoint.pathname.endsWith("/orders/by-number") && number === "O-4003")
        ) {
          return Promise.resolve(Response.json(order));
        }
        if (endpoint.pathname.endsWith("/orders/by-number")) {
          return Promise.resolve(
            Response.json({ error: { message: "Order not found" } }, { status: 404 }),
          );
        }
        return Promise.resolve(Response.json([]));
      }),
    );
  });
  afterEach(() => vi.unstubAllGlobals());

  it("loads a direct order-number URL and shows the number in the breadcrumb", async () => {
    renderDetail("/orders/O-4003");
    expect(
      await screen.findByRole("heading", { name: "O-4003" }, { timeout: 8000 }),
    ).toBeInTheDocument();
    expect(
      within(screen.getByRole("navigation", { name: "Breadcrumb" })).getByText("O-4003"),
    ).toBeInTheDocument();
    expect(screen.getByLabelText("Current URL")).toHaveTextContent("/orders/O-4003");
  });

  it("resolves a numeric legacy URL to the canonical order number", async () => {
    renderDetail("/orders/20");
    expect(
      await screen.findByRole("heading", { name: "O-4003" }, { timeout: 8000 }),
    ).toBeInTheDocument();
    expect(screen.getByLabelText("Current URL")).toHaveTextContent("/orders/O-4003");
  });

  it("shows a not-found state rather than an API error on an unknown order number", async () => {
    renderDetail("/orders/MISSING");
    expect(
      await screen.findByText("Order not found", undefined, { timeout: 8000 }),
    ).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Back to orders" })).toHaveAttribute("href", "/orders");
  });

  it("preserves a numeric order number separately from a legacy database ID", () => {
    expect(orderDetailPath("20")).toBe("/orders/20?by=number");
    expect(readOrderReference("/orders/20", "?by=number")).toBe("20");
    expect(readOrderReference("/orders/20", "")).toBe(20);
    expect(readOrderReference(orderDetailPath("A+B %/7"), "")).toBe("A+B %/7");
  });
});

function orderWithShipment(shipped: boolean): OrderDetail {
  return {
    ...order,
    version: shipped ? 4 : 3,
    status: shipped ? "PARTIALLY_SHIPPED" : "FULFILLING",
    priority: "MED",
    requested_ship_date: "2026-12-15",
    preferred_location_id: 1,
    confirmed_at: null,
    canceled_at: null,
    cancel_reason: null,
    order_risk: 65,
    lines: [
      {
        id: 25,
        sku_id: 7,
        requested_qty: 12,
        shipped_qty: shipped ? 1 : 0,
        preferred_location_id: 1,
        manual_promised_date: null,
        manual_override_reason: null,
        effective_promise: null,
        canceled_at: null,
        plan: {
          planned_location_id: 1,
          allocated_qty: shipped ? 0 : 1,
          backordered_qty: 11,
          promised_ship_date: null,
          promise_reason: "Limited stock",
          is_preview: false,
        },
        allocations: shipped
          ? []
          : [
              {
                id: 1,
                location_id: 1,
                source_type: "ON_HAND",
                receipt_id: null,
                qty: 1,
                available_date: "2026-12-13",
              },
            ],
        shipments: shipped
          ? [
              {
                id: 6,
                location_id: 1,
                qty: 1,
                shipped_at: "2026-12-13T03:31:56",
                actor: "planner-test",
              },
            ]
          : [],
        open_exceptions: [],
      },
    ],
  };
}

function mockShipmentApi(initiallyShipped: boolean, override?: Partial<OrderDetail>) {
  let shipped = initiallyShipped;
  const mutations: string[] = [];
  let orderNumberReads = 0;
  vi.stubGlobal("localStorage", { getItem: vi.fn(() => null), setItem: vi.fn() });
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: RequestInfo | URL) => {
      const url = new URL(input instanceof Request ? input.url : String(input));
      if (url.pathname.endsWith("/actions/split-shipment")) {
        mutations.push(url.pathname);
        shipped = true;
        return Response.json({ status: "PARTIALLY_SHIPPED" });
      }
      if (url.pathname.endsWith("/orders/by-number")) {
        orderNumberReads += 1;
        return Response.json({ ...orderWithShipment(shipped), ...override });
      }
      if (url.pathname.endsWith("/orders/20"))
        return Response.json({ ...orderWithShipment(shipped), ...override });
      if (url.pathname.endsWith("/skus")) {
        return Response.json([{ id: 7, sku_code: "SKU-1007", name: "Noise-Cancel Headset" }]);
      }
      if (url.pathname.endsWith("/locations")) {
        return Response.json([{ id: 1, code: "BOM", name: "Mumbai" }]);
      }
      return Response.json([]);
    }),
  );
  return { mutations, detailReads: () => orderNumberReads };
}

describe("Partial shipment reporting", () => {
  afterEach(() => vi.unstubAllGlobals());

  it("shows remaining quantities and a separate factual dispatch record", async () => {
    mockShipmentApi(true);
    renderDetail("/orders/O-4003");
    const history = await screen.findByRole("table", { name: "Completed shipments" });
    expect(await within(history).findByText("Mumbai (BOM)")).toBeInTheDocument();
    expect(within(history).getByText("Noise-Cancel Headset (SKU-1007)")).toBeInTheDocument();
    expect(within(history).getByText("planner-test")).toBeInTheDocument();
    expect(within(history).getByText(/IST/)).toHaveTextContent(/9:01/);
    const table = screen.getByRole("table", { name: "Order Lines" });
    expect(within(table).getByRole("columnheader", { name: "Outstanding" })).toBeInTheDocument();
    const row = within(table).getByRole("row", { name: /Noise-Cancel Headset/ });
    expect(
      within(row)
        .getAllByRole("cell")
        .slice(1, 6)
        .map((cell) => cell.textContent),
    ).toEqual(["12", "1", "11", "0", "11"]);
  });

  it("opens one shared partial dialog and refreshes the order-number cache on shipment", async () => {
    const api = mockShipmentApi(false);
    renderDetail("/orders/O-4003", "planner");
    fireEvent.click(await screen.findByRole("button", { name: "Split Shipment" }));
    const dialog = await screen.findByRole("dialog", { name: "Split Shipment" });
    expect(screen.getAllByRole("dialog")).toHaveLength(1);
    fireEvent.change(within(dialog).getByLabelText("Reason"), {
      target: { value: "Expedite one" },
    });
    const confirm = within(dialog).getByRole("button", { name: "Confirm and Ship" });
    await waitFor(() => expect(confirm).toBeEnabled());
    fireEvent.click(confirm);
    expect(await screen.findByRole("table", { name: "Completed shipments" })).toBeInTheDocument();
    expect(api.mutations).toEqual(["/api/v1/actions/split-shipment"]);
    expect(api.detailReads()).toBeGreaterThan(1);
  });
});

describe("Order-line lifecycle controls", () => {
  afterEach(() => vi.unstubAllGlobals());

  it.each([
    ["SHIPPED", "supervisor", false],
    ["CANCELED", "planner", false],
    ["PARTIALLY_SHIPPED", "supervisor", true],
    ["FULFILLING", "support", false],
  ] as const)("enforces status %s and role %s", async (status, role, canEdit) => {
    const line = orderWithShipment(false).lines[0];
    mockShipmentApi(false, { status, lines: [line, { ...line, id: 26 }] });
    renderDetail("/orders/O-4003", role);
    await screen.findByRole("table", { name: "Order Lines" });

    for (const action of ["Add Line", "Edit Qty", "Remove"]) {
      expect(screen.queryAllByRole("button", { name: action }).length > 0).toBe(canEdit);
    }
    expect(screen.getAllByRole("button", { name: "Timeline" })).toHaveLength(2);
  });
});
