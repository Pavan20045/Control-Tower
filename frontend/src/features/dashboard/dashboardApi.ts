import { baseApi } from "../../app/baseApi";
import type { ExceptionType, OrderStatus } from "../../types/api";

export interface DashboardCounts {
  total_orders: number;
  active_orders: number;
  order_status_counts: Record<OrderStatus, number>;
  open_exceptions: number;
  high_critical_exceptions: number;
  exception_type_counts: Record<ExceptionType, number>;
}

export const dashboardApi = baseApi.injectEndpoints({
  endpoints: (build) => ({
    getDashboardCounts: build.query<DashboardCounts, void>({
      query: () => "/dashboard/counts",
      providesTags: ["orders", "exceptions"],
    }),
  }),
});

export const { useGetDashboardCountsQuery } = dashboardApi;
