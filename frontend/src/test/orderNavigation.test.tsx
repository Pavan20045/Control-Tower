import { screen, within } from "@testing-library/react";
import { Route, Routes, useLocation } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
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

function renderDetail(route: string) {
  renderWithProviders(
    <AppShell>
      <CurrentLocation />
      <Routes>
        <Route path="/orders/:orderReference" element={<OrderDetailPage />} />
      </Routes>
    </AppShell>,
    { route, role: "guest" },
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
