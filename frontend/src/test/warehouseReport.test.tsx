import { fireEvent, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { WarehouseIntelligenceReport } from "../features/supervisor/WarehouseIntelligenceReport";
import type { WarehouseReport } from "../features/supervisor/supervisorApi";
import { renderWithProviders } from "./testUtils";

const location = { id: 1, code: "BOM", name: "Mumbai" };
const response: WarehouseReport = {
  period: "custom",
  date_from: "2026-12-08",
  date_to: "2026-12-13",
  timezone: "Asia/Kolkata",
  generated_at: "2026-12-13T04:30:00Z",
  source: "rules",
  model: null,
  notice: "AI unavailable. Local rule-based report shown.",
  executive_summary: "Check stock for uncovered demand.",
  evidence: {
    issues: [
      {
        issue_id: 7,
        explanation: "Only 4 units are physically allocated.",
        evidence_refs: ["R-101"],
        links: [
          { label: "View evidence receipt R-101", path: "/supply?tab=receipts&receipt_id=9" },
        ],
      },
    ],
    scope_notes: ["Inventory is a current snapshot."],
  },
  recommendations: [
    {
      rank: 1,
      title: "Review dispatch",
      reason: "Open demand",
      tradeoff: "May require a split",
      issue_id: 7,
      urgency: "HIGH",
      risk_score: 81,
    },
  ],
  snapshot: {
    generated_at: "2026-12-13T04:29:00Z",
    filters: { locations: [location], skus: [] },
    kpis: {
      total_warehouses: 1,
      active_orders: 1,
      critical_exceptions: 0,
      high_exceptions: 1,
      affected_orders: 1,
      backordered_by_uom: [{ qty: 2, uom: "each" }],
      delayed_receipts: 0,
      overdue_receipts: 0,
      ready_orders: 1,
      partially_shipped_orders: 0,
      completed_shipments: 1,
    },
    warehouse_rows: [],
    issues: {
      page: 1,
      page_size: 20,
      total: 1,
      items: [
        {
          id: 7,
          order_id: 11,
          order_number: "O-2001",
          customer_name: "Example Customer",
          sku_id: 4,
          sku_code: "SKU-1004",
          product_name: "Display",
          location_id: 1,
          warehouse_name: "Mumbai",
          warehouse_code: "BOM",
          severity: "HIGH",
          risk_score: 81,
          type: "BACKORDER",
          quantity: 2,
          uom: "each",
          requested_ship_date: "2026-12-12",
          promised_ship_date: null,
          first_detected_at: "2026-12-12T07:15:00Z",
          message: "Two more units needed.",
          recommendation: "Check another warehouse.",
        },
      ],
    },
    charts: {
      exception_severity: [],
      inventory: [],
      backordered_skus: [],
      fulfillment_status: [],
      dispatch_readiness: [],
      history: [],
    },
    unassigned: {
      outstanding_by_uom: [],
      backordered_by_uom: [],
      exceptions_by_severity: { CRITICAL: 0, HIGH: 0, MEDIUM: 0, LOW: 0 },
    },
  },
};

describe("Warehouse intelligence report", () => {
  afterEach(() => vi.unstubAllGlobals());

  it("uses exact custom scope, shows fallback provenance and verified navigation, and regenerates with a new key", async () => {
    const calls: { request: Request; body: unknown }[] = [];
    vi.stubGlobal(
      "fetch",
      vi.fn(async (request: Request) => {
        if (request.url.endsWith("/supervisor/reports")) {
          calls.push({ request, body: await request.clone().json() });
          return Response.json(response);
        }
        return Response.json([]);
      }),
    );
    renderWithProviders(
      <WarehouseIntelligenceReport locations={[location]} currentLocation={1} />,
      {
        route: "/supervisor",
        role: "supervisor",
      },
    );
    fireEvent.click(screen.getByRole("button", { name: "Open Warehouse Intelligence Report" }));
    fireEvent.click(screen.getByRole("button", { name: "Report period" }));
    fireEvent.click(screen.getByRole("option", { name: "Custom date range" }));
    const generate = screen.getByRole("button", { name: "Generate report" });
    expect(generate).toBeDisabled();
    fireEvent.change(screen.getByLabelText("Report start date (IST)"), {
      target: { value: "2026-12-08" },
    });
    fireEvent.change(screen.getByLabelText("Report end date (IST)"), {
      target: { value: "2026-12-13" },
    });
    fireEvent.click(generate);
    expect(await screen.findByText("Deterministic rules (not live AI)")).toBeInTheDocument();
    expect(screen.getByText(response.notice!)).toBeInTheDocument();
    expect(screen.getByText(/10:00 AM IST/)).toBeInTheDocument();
    expect(screen.getByText(/09:59 AM IST/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "View evidence receipt R-101" })).toHaveAttribute(
      "href",
      "/supply?tab=receipts&receipt_id=9",
    );
    expect(
      screen.getByRole("heading", { name: /Recommended Corrective Actions/ }),
    ).toBeInTheDocument();
    expect(calls[0].request.method).toBe("POST");
    expect(calls[0].body).toEqual({
      period: "custom",
      location_id: 1,
      date_from: "2026-12-08",
      date_to: "2026-12-13",
    });
    fireEvent.click(screen.getByRole("button", { name: "Regenerate report" }));
    await waitFor(() => expect(calls).toHaveLength(2));
    expect(calls[0].request.headers.get("Idempotency-Key")).not.toEqual(
      calls[1].request.headers.get("Idempotency-Key"),
    );
  });

  it("does not render report controls for Planner", () => {
    renderWithProviders(<WarehouseIntelligenceReport locations={[]} />, { role: "planner" });
    expect(
      screen.queryByRole("button", { name: /Open Warehouse Intelligence/ }),
    ).not.toBeInTheDocument();
  });
});
