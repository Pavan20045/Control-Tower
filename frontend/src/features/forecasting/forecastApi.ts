import { baseApi } from "../../app/baseApi";

export const FORECAST_HORIZONS = [7, 14, 30, 60, 90] as const;
export type ForecastHorizon = (typeof FORECAST_HORIZONS)[number];

export interface ForecastScope {
  sku_id: number;
  location_id: number;
  horizon_days: ForecastHorizon;
}

export interface DemandPoint {
  date: string;
  quantity: number;
}

export type HistoryProvenance = "synthetic_demo" | "mixed" | "operational" | "none";

export interface DemandForecast extends ForecastScope {
  as_of: string;
  timezone: string;
  uom: string | null;
  status: "ready" | "insufficient_data";
  history_provenance?: HistoryProvenance;
  history: DemandPoint[];
  forecast: DemandPoint[];
  forecast_total: number | null;
  average_daily_demand: number | null;
  trend: "increasing" | "decreasing" | "stable" | "unknown";
  method: "moving_average" | "exponential_smoothing" | "intermittent" | null;
  methodology: string;
  reliability: {
    message: string;
    validation_points: number;
    mae: number | null;
  };
  notes: string[];
}

const forecastApi = baseApi.injectEndpoints({
  endpoints: (build) => ({
    getDemandForecast: build.query<DemandForecast, ForecastScope>({
      query: (params) => ({ url: "/forecasting/demand", params }),
      providesTags: ["orders", "order", "locations", "skus"],
    }),
  }),
});

export const { useGetDemandForecastQuery } = forecastApi;
