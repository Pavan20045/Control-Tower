import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { SupervisorDashboardPage } from "../features/supervisor/SupervisorDashboardPage";
import type { SupervisorDashboardData } from "../features/supervisor/supervisorApi";
import { ExceptionsPage } from "../pages/ExceptionsPage";
import { renderWithProviders } from "./testUtils";

const warehouse = { id: 1, code: "BOM", name: "Mumbai" };
const severity = { CRITICAL: 1, HIGH: 0, MEDIUM: 0, LOW: 0 };
const stock = { uom: "each", on_hand: 9, reserved: 5, unallocated: 4 };
const fixture: SupervisorDashboardData = {
  generated_at: "2026-12-13T04:30:00Z",
  filters: {
    locations: [warehouse],
    skus: [{ id: 7, sku_code: "S-7", name: "Demo part", uom: "each" }],
  },
  kpis: {
    total_warehouses: 1,
    active_orders: 22,
    critical_exceptions: 1,
    high_exceptions: 0,
    affected_orders: 1,
    backordered_by_uom: [
      { qty: 5, uom: "each" },
      { qty: 2, uom: "box" },
    ],
    delayed_receipts: 2,
    overdue_receipts: 3,
    ready_orders: 8,
    partially_shipped_orders: 3,
    completed_shipments: 9,
  },
  warehouse_rows: [
    {
      ...warehouse,
      stocked_skus: 1,
      inventory_by_uom: [stock],
      inbound_by_uom: [],
      outstanding_by_uom: [{ qty: 5, uom: "each" }],
      backordered_by_uom: [{ qty: 2, uom: "each" }],
      ready_full: 1,
      ready_partial: 1,
      delayed_receipts: 1,
      canceled_receipts: 0,
      exceptions_by_severity: severity,
      highest_risk: 83,
    },
  ],
  issues: {
    total: 16,
    page: 1,
    page_size: 15,
    items: [
      {
        id: 34,
        order_id: 82,
        order_number: "O-82",
        customer_name: "Blue Goods",
        sku_id: 7,
        sku_code: "S-7",
        product_name: "Demo part",
        location_id: 1,
        warehouse_name: "Mumbai",
        warehouse_code: "BOM",
        severity: "CRITICAL",
        risk_score: 83,
        type: "BACKORDER",
        quantity: 5,
        uom: "each",
        requested_ship_date: "2026-12-13",
        promised_ship_date: null,
        first_detected_at: "2026-12-12T20:00:00Z",
        message: "Five units are not allocated.",
        recommendation: "Review alternate warehouses.",
      },
    ],
  },
  charts: {
    exception_severity: [{ ...warehouse, ...severity }],
    inventory: [
      { ...warehouse, ...stock },
      { ...warehouse, ...stock, uom: "box" },
    ],
    backordered_skus: [
      { sku_id: 7, sku_code: "S-7", product_name: "Demo part", uom: "each", qty: 2 },
    ],
    fulfillment_status: [{ status: "FULFILLING", count: 22 }],
    dispatch_readiness: [{ status: "READY_FULL", count: 8 }],
    history: [
      { date: "2026-12-13", uom: "each", shipped_qty: 9, inventory_in: 3, inventory_out: 11 },
    ],
  },
  unassigned: {
    outstanding_by_uom: [{ qty: 3, uom: "box" }],
    backordered_by_uom: [],
    exceptions_by_severity: { CRITICAL: 0, HIGH: 0, MEDIUM: 0, LOW: 0 },
  },
};

function mockApi() {
  const calls: URL[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: RequestInfo | URL) => {
      const url = new URL(input instanceof Request ? input.url : String(input));
      calls.push(url);
      if (url.pathname.endsWith("/supervisor/dashboard")) {
        const page = Number(url.searchParams.get("issue_page")) || 1;
        return Response.json({ ...fixture, issues: { ...fixture.issues, page } });
      }
      if (url.pathname.endsWith("/exceptions")) {
        const item = fixture.issues.items[0];
        return Response.json([{ ...item, resolved_at: null, line_id: 2 }]);
      }
      return Response.json([]);
    }),
  );
  return calls;
}

describe("Supervisor dashboard", () => {
  afterEach(() => vi.unstubAllGlobals());

  it("renders critical work first, links exact issues and keeps units of measure distinct", async () => {
    const calls = mockApi();
    renderWithProviders(<SupervisorDashboardPage />, { route: "/supervisor", role: "supervisor" });
    const issue = await screen.findByRole("region", {
      name: "Critical Issues: Immediate Attention",
    });
    const overview = screen.getByRole("region", { name: "Operations overview" });
    expect(issue.compareDocumentPosition(overview) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(within(issue).getByText("Review alternate warehouses.")).toBeInTheDocument();
    expect(within(issue).getByRole("link", { name: "View Exception" })).toHaveAttribute(
      "href",
      "/exceptions?status=all&exception_id=34",
    );
    expect(within(overview).getByText("5 each")).toBeInTheDocument();
    expect(within(overview).getByText("2 box")).toBeInTheDocument();
    expect(screen.getByText("No warehouse assignment")).toBeInTheDocument();
    expect(screen.getByText(/Last updated: .*10:00 AM IST/)).toBeInTheDocument();
    fireEvent.click(within(issue).getByRole("button", { name: "Next" }));
    await waitFor(() =>
      expect(calls.some((url) => url.searchParams.get("issue_page") === "2")).toBe(true),
    );
    expect(
      await within(await screen.findByRole("region", { name: "Operations overview" })).findByText(
        "22",
      ),
    ).toBeInTheDocument();
  });

  it("drills down from severity charts, sends filters and refetches on request", async () => {
    const calls = mockApi();
    renderWithProviders(<SupervisorDashboardPage />, { route: "/supervisor", role: "supervisor" });
    fireEvent.click(await screen.findByRole("button", { name: "BOM: 1 Critical exceptions" }));
    await waitFor(() =>
      expect(
        calls.some(
          (url) =>
            url.searchParams.get("severity") === "CRITICAL" &&
            url.searchParams.get("location_id") === "1",
        ),
      ).toBe(true),
    );
    fireEvent.change(screen.getByLabelText("Minimum risk"), { target: { value: "80" } });
    await waitFor(() =>
      expect(calls.some((url) => url.searchParams.get("min_risk") === "80")).toBe(true),
    );
    const requestCount = calls.length;
    const refresh = screen.getByRole("button", { name: /^Refresh/ });
    await waitFor(() => expect(refresh).not.toBeDisabled());
    fireEvent.click(refresh);
    await waitFor(() => expect(calls.length).toBeGreaterThan(requestCount));
  });

  it("opens exactly one linked exception with the Supervisor’s inherited planner controls", async () => {
    const calls = mockApi();
    renderWithProviders(<ExceptionsPage />, {
      route: "/exceptions?status=all&exception_id=34",
      role: "supervisor",
    });
    expect(await screen.findByText(/Showing exception #34/)).toBeInTheDocument();
    expect(await screen.findByText("Five units are not allocated.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Explain/ })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Actions/ })).toBeInTheDocument();
    expect(calls.some((url) => url.searchParams.get("exception_id") === "34")).toBe(true);
  });
});
