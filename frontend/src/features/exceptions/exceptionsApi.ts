import { baseApi } from "../../app/baseApi";
import { supplyPlanningTags } from "../../app/planningCacheTags";
import type { ExceptionItem, ExceptionSummary, ExceptionType, Priority } from "../../types/api";

export interface ExceptionsQueryParams {
  status?: "open" | "resolved" | "all";
  type?: ExceptionType;
  priority?: Priority;
  exception_id?: number;
  sku_id?: number;
  location_id?: number;
  page?: number;
  page_size?: number;
}

interface OpenExceptionCounts {
  by_sku: Record<string, number>;
  by_location: Record<string, number>;
  backorder_sku_ids: number[];
}

export const exceptionsApi = baseApi.injectEndpoints({
  endpoints: (builder) => ({
    getExceptions: builder.query<ExceptionItem[], ExceptionsQueryParams>({
      query: (params) => {
        const sp = new URLSearchParams();
        if (params.status) sp.set("status", params.status);
        if (params.type) sp.set("type", params.type);
        if (params.priority) sp.set("priority", params.priority);
        if (params.exception_id) sp.set("exception_id", String(params.exception_id));
        if (params.sku_id) sp.set("sku_id", String(params.sku_id));
        if (params.location_id) sp.set("location_id", String(params.location_id));
        if (params.page) sp.set("page", String(params.page));
        if (params.page_size) sp.set("page_size", String(params.page_size));
        return `/exceptions?${sp.toString()}`;
      },
      providesTags: ["exceptions"],
    }),
    getOpenExceptionCounts: builder.query<OpenExceptionCounts, void>({
      query: () => "/exceptions/open-counts",
      providesTags: ["exceptions"],
    }),
    expediteReceipt: builder.mutation<
      { receipt_id: number; version: number },
      {
        receipt_id: number;
        receipt_version: number;
        new_expected_arrival_time: string;
        reason: string;
        idempotencyKey: string;
      }
    >({
      query: ({ idempotencyKey, ...body }) => ({
        url: "/actions/expedite-receipt",
        method: "POST",
        body,
        headers: { "Idempotency-Key": idempotencyKey },
      }),
      invalidatesTags: supplyPlanningTags,
    }),
    getExceptionSummary: builder.mutation<
      ExceptionSummary,
      { orderId: number; idempotencyKey: string }
    >({
      query: ({ orderId, idempotencyKey }) => ({
        url: `/ai/orders/${orderId}/exception-summary`,
        method: "POST",
        body: {},
        headers: { "Idempotency-Key": idempotencyKey },
      }),
    }),
  }),
});

export const {
  useGetExceptionsQuery,
  useGetOpenExceptionCountsQuery,
  useExpediteReceiptMutation,
  useGetExceptionSummaryMutation,
} = exceptionsApi;
