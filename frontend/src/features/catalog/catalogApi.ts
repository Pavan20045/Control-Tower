import { baseApi } from "../../app/baseApi";
import type { Location, Sku, TimelineEvent } from "../../types/api";

export const catalogApi = baseApi.injectEndpoints({
  endpoints: (builder) => ({
    getSkus: builder.query<Sku[], void>({
      query: () => "/skus",
      providesTags: ["skus"],
    }),
    getLocations: builder.query<Location[], void>({
      query: () => "/locations",
      providesTags: ["locations"],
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

export const { useGetSkusQuery, useGetLocationsQuery, useGetSkuTimelineQuery } = catalogApi;
