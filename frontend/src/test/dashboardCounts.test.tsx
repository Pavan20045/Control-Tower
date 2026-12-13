import { screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { DashboardPage } from "../pages/DashboardPage";
import { OrdersListPage } from "../pages/OrdersListPage";
import { renderWithProviders } from "./testUtils";

const counts = {
  total_orders: 127,
  active_orders: 107,
  order_status_counts: { CONFIRMED: 107, DRAFT: 5, SHIPPED: 15 },
  open_exceptions: 106,
  high_critical_exceptions: 66,
  exception_type_counts: { BACKORDER: 101, LATE_PROMISE: 5 },
};

function mockDashboard() {
  const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
    const href = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
    const { pathname, searchParams } = new URL(href, "http://localhost");
    if (pathname.endsWith("/dashboard/counts")) return Response.json(counts);
    if (pathname.endsWith("/orders")) {
      return Response.json({
        items: [],
        total: 127,
        page: 1,
        page_size: Number(searchParams.get("page_size")),
      });
    }
    return Response.json([]);
  });
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

function assertKpi(name: string, value: string) {
  const card = screen.getByText(name, { exact: true }).parentElement;
  expect(card).not.toBeNull();
  expect(within(card!).getByText(value, { exact: true })).toBeVisible();
}

describe("Full-scope dashboard counts", () => {
  afterEach(() => vi.unstubAllGlobals());

  it("renders authoritative counts and distributions beyond the visible risk page", async () => {
    mockDashboard();
    renderWithProviders(<DashboardPage />);
    await screen.findByText("Active orders", { exact: true });
    assertKpi("Active orders", "107");
    assertKpi("Open exceptions", "106");
    assertKpi("High / Critical", "66");
    expect(screen.getByRole("link", { name: "CONFIRMED 107" })).toBeVisible();
    expect(screen.getByRole("link", { name: "BACKORDER 101" })).toBeVisible();
  });

  it("uses the same aggregate on Orders without fetching an extra 100-row list", async () => {
    const fetchMock = mockDashboard();
    renderWithProviders(<OrdersListPage />);
    await screen.findByText("107");
    assertKpi("Total orders", "127");
    assertKpi("Draft orders", "5");
    assertKpi("Shipped orders", "15");
    const urls = fetchMock.mock.calls.map(([request]) =>
      typeof request === "string" ? request : request instanceof URL ? request.href : request.url,
    );
    expect(urls).toContain("http://localhost/api/v1/dashboard/counts");
    expect(urls.some((url) => /\/orders\?.*page_size=100/.test(url))).toBe(false);
  });
});
