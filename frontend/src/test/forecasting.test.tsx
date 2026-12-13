import { fireEvent, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { AppShell } from "../components/AppShell";
import { ForecastingRoute } from "../features/forecasting/ForecastingRoute";
import type { DemandForecast, ForecastHorizon } from "../features/forecasting/forecastApi";
import type { Role } from "../types/api";
import { renderWithProviders } from "./testUtils";

function sample(horizon: ForecastHorizon = 14): DemandForecast {
  return {
    sku_id: 10,
    location_id: 20,
    horizon_days: horizon,
    as_of: "2026-12-12",
    timezone: "Asia/Kolkata",
    uom: "each",
    status: "ready",
    history: [
      { date: "2026-12-11", quantity: 2 },
      { date: "2026-12-12", quantity: 4 },
    ],
    forecast: Array.from({ length: horizon }, (_, index) => ({
      date: new Date(Date.UTC(2026, 11, 13 + index)).toISOString().slice(0, 10),
      quantity: 3,
    })),
    forecast_total: 3 * horizon,
    average_daily_demand: 3,
    trend: "increasing",
    method: "exponential_smoothing",
    methodology: "Chronological validation selected this forecast.",
    reliability: { message: "No calibrated interval.", validation_points: 8, mae: 1 },
    notes: ["Uses orders assigned to this warehouse."],
  };
}

function mockForecast(response: (params: URLSearchParams) => Promise<Response> | Response) {
  const demand = vi.fn(response);
  const fetcher = vi.fn(async (input: RequestInfo | URL) => {
    const href = input instanceof Request ? input.url : String(input);
    const { pathname, searchParams } = new URL(href, "http://localhost");
    if (pathname.endsWith("/me")) return Response.json({ role: "guest" });
    if (pathname.endsWith("/skus")) {
      return Response.json([{ id: 10, sku_code: "SKU-1", name: "Monitor", uom: "each" }]);
    }
    if (pathname.endsWith("/locations")) {
      return Response.json([{ id: 20, code: "BOM", name: "Mumbai" }]);
    }
    if (pathname.endsWith("/forecasting/demand")) return demand(searchParams);
    return new Response(null, { status: 404 });
  });
  vi.stubGlobal("fetch", fetcher);
  return { demand, fetcher };
}

function select(label: string, option: string | RegExp) {
  fireEvent.click(screen.getByRole("button", { name: label }));
  fireEvent.click(screen.getByRole("option", { name: option }));
}

async function chooseScope() {
  await screen.findByRole("button", { name: /^SKU$/ });
  fireEvent.click(screen.getByRole("button", { name: /^SKU$/ }));
  fireEvent.click(await screen.findByRole("option", { name: /SKU-1 · Monitor/ }));
  fireEvent.click(screen.getByRole("button", { name: /^Warehouse$/ }));
  fireEvent.click(await screen.findByRole("option", { name: /BOM · Mumbai/ }));
}

function renderForecasting(role: Role = "planner") {
  return renderWithProviders(
    <AppShell>
      <ForecastingRoute />
    </AppShell>,
    { route: "/forecasting", role },
  );
}

describe("Forecasting", () => {
  beforeEach(() => {
    vi.stubGlobal("localStorage", { getItem: vi.fn(() => null), setItem: vi.fn() });
  });
  afterEach(() => vi.unstubAllGlobals());

  it.each(["planner", "supervisor"] as const)(
    "offers a manually requested forecast to %s and refreshes the same scope",
    async (role) => {
      const { demand } = mockForecast(() => Response.json(sample()));
      renderForecasting(role);
      expect(screen.getByRole("link", { name: "Forecasting" })).toHaveAttribute(
        "href",
        "/forecasting",
      );
      await chooseScope();
      expect(demand).not.toHaveBeenCalled();
      fireEvent.click(screen.getByRole("button", { name: "Generate Forecast" }));
      expect(await screen.findByRole("heading", { name: "Forecast results" })).toBeVisible();
      expect(demand.mock.calls[0][0].toString()).toBe("sku_id=10&location_id=20&horizon_days=14");
      expect(screen.getByRole("img", { name: "Historical and forecast demand" })).toBeVisible();
      expect(screen.getByText("42 each")).toBeVisible();
      expect(screen.getByText(/Validation mean absolute error/)).toBeVisible();
      expect(
        screen.queryByRole("complementary", { name: "Forecast history provenance" }),
      ).not.toBeInTheDocument();
      fireEvent.click(screen.getByRole("button", { name: "Refresh" }));
      await waitFor(() => expect(demand).toHaveBeenCalledTimes(2));
      expect(demand.mock.calls[1][0].toString()).toBe(demand.mock.calls[0][0].toString());
      await screen.findByRole("heading", { name: "Forecast results" });
    },
  );

  it("does not retain stale results after filter changes or fabricate a sparse prediction", async () => {
    const insufficient: DemandForecast = {
      ...sample(30),
      status: "insufficient_data",
      forecast: [],
      forecast_total: null,
      average_daily_demand: null,
      trend: "unknown",
      method: null,
      reliability: { message: "Not enough observed demand.", validation_points: 0, mae: null },
    };
    const { demand } = mockForecast((params) =>
      Response.json(params.get("horizon_days") === "30" ? insufficient : sample()),
    );
    renderForecasting();
    await chooseScope();
    fireEvent.click(screen.getByRole("button", { name: "Generate Forecast" }));
    await screen.findByText("42 each");
    select("Forecast horizon", "30 days");
    expect(screen.queryByText("42 each")).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Refresh" })).toBeDisabled();
    expect(demand).toHaveBeenCalledTimes(1);
    fireEvent.click(screen.getByRole("button", { name: "Generate Forecast" }));
    expect(
      await screen.findByRole("heading", { name: "Insufficient historical data" }),
    ).toBeVisible();
    expect(screen.queryByText("Predicted demand")).not.toBeInTheDocument();
    expect(screen.queryByText(/Validation mean absolute error/)).not.toBeInTheDocument();
    expect(screen.getByText("Not enough observed demand.")).toBeVisible();
  });

  it.each([
    ["synthetic_demo", "Synthetic demo history"],
    ["mixed", "Mixed operational and synthetic demo history"],
  ] as const)(
    "discloses %s demand and does not present MAE as real-world accuracy",
    async (provenance, label) => {
      mockForecast(() => Response.json({ ...sample(), history_provenance: provenance }));
      renderForecasting();
      await chooseScope();
      fireEvent.click(screen.getByRole("button", { name: "Generate Forecast" }));
      expect(await screen.findByText(label)).toBeVisible();
      expect(
        screen.getByText(/Do not use them as evidence of real-world forecast accuracy/),
      ).toBeVisible();
      expect(
        screen.getByText(
          /Demo-inclusive validation mean absolute error.*does not measure real-world accuracy/,
        ),
      ).toBeVisible();
    },
  );

  it.each(["guest", "support"] as const)("blocks direct access for %s", async (role) => {
    const { demand, fetcher } = mockForecast(() => Response.json(sample()));
    renderForecasting(role);
    expect(
      await screen.findByText("Forecasting is available to Planner and Supervisor roles."),
    ).toBeVisible();
    expect(screen.queryByRole("link", { name: "Forecasting" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Generate Forecast" })).not.toBeInTheDocument();
    expect(demand).not.toHaveBeenCalled();
    expect(fetcher.mock.calls.some(([input]) => input instanceof Request)).toBe(false);
  });
});
