import { baseApi } from "../../app/baseApi";
import type { Location, Sku, TimelineEvent } from "../../types/api";

export const catalogApi = baseApi.injectEndpoints({
  endpoints: (builder) => ({
    getSkus: builder.query<Sku[], void>({
      query: () => "/skus",
      providesTags: ["skus"],
    }),
    getSku: builder.query<Sku, number>({
      query: (id) => `/skus/${id}`,
      providesTags: (_res, _err, id) => [{ type: "skus", id }],
    }),
    createSku: builder.mutation<
      Sku,
      {
        sku_code: string;
        name: string;
        unit_of_measure?: string;
        lead_time_days: number;
        idempotencyKey: string;
      }
    >({
      query: ({ idempotencyKey, ...body }) => ({
        url: "/skus",
        method: "POST",
        headers: { "Idempotency-Key": idempotencyKey },
        body,
      }),
      invalidatesTags: ["skus"],
    }),
    updateSku: builder.mutation<
      Sku,
      { id: number; version: number; name?: string; lead_time_days?: number }
    >({
      query: ({ id, ...body }) => ({
        url: `/skus/${id}`,
        method: "PATCH",
        body,
      }),
      invalidatesTags: (_res, _err, { id }) => ["skus", { type: "skus", id }],
    }),
    getLocations: builder.query<Location[], void>({
      query: () => "/locations",
      providesTags: ["locations"],
    }),
    getLocation: builder.query<Location, number>({
      query: (id) => `/locations/${id}`,
      providesTags: (_res, _err, id) => [{ type: "locations", id }],
    }),
    createLocation: builder.mutation<
      Location,
      { code: string; name: string; timezone: string; idempotencyKey: string }
    >({
      query: ({ idempotencyKey, ...body }) => ({
        url: "/locations",
        method: "POST",
        headers: { "Idempotency-Key": idempotencyKey },
        body,
      }),
      invalidatesTags: ["locations"],
    }),
    updateLocation: builder.mutation<
      Location,
      { id: number; version: number; name?: string; timezone?: string }
    >({
      query: ({ id, ...body }) => ({
        url: `/locations/${id}`,
        method: "PATCH",
        body,
      }),
      invalidatesTags: (_res, _err, { id }) => ["locations", { type: "locations", id }],
    }),
    getSkuTimeline: builder.query<TimelineEvent[], { skuId: number; locationIds?: number[] }>({
      query: ({ skuId, locationIds }) => {
        const params = locationIds?.length ? `?location_ids=${locationIds.join(",")}` : "";
        return `/skus/${skuId}/timeline${params}`;
      },
      providesTags: (_res, _err, arg) => [{ type: "timeline", id: arg.skuId }],
    }),
  }),
});

export const {
  useGetSkusQuery,
  useGetSkuQuery,
  useCreateSkuMutation,
  useUpdateSkuMutation,
  useGetLocationsQuery,
  useGetLocationQuery,
  useCreateLocationMutation,
  useUpdateLocationMutation,
  useGetSkuTimelineQuery,
} = catalogApi;
