import { baseApi } from "../../app/baseApi";
import type { AiProposal } from "../../types/api";

export const aiApi = baseApi.injectEndpoints({
  endpoints: (builder) => ({
    getProposals: builder.query<AiProposal[], void>({
      query: () => "/ai/proposals",
      providesTags: ["orders"],
    }),
    createProposal: builder.mutation<AiProposal, { note: string; idempotencyKey: string }>({
      query: ({ note, idempotencyKey }) => ({
        url: "/ai/proposals",
        method: "POST",
        headers: { "Idempotency-Key": idempotencyKey },
        body: { note },
      }),
      invalidatesTags: ["orders"],
    }),
    previewProposal: builder.mutation<
      AiProposal,
      { id: number; action_indices: number[]; idempotencyKey: string }
    >({
      query: ({ id, action_indices, idempotencyKey }) => ({
        url: `/ai/proposals/${id}/preview`,
        method: "POST",
        headers: { "Idempotency-Key": idempotencyKey },
        body: { action_indices },
      }),
    }),
    confirmProposal: builder.mutation<
      AiProposal,
      { id: number; action_indices: number[]; preview_hash: string; idempotencyKey: string }
    >({
      query: ({ id, action_indices, preview_hash, idempotencyKey }) => ({
        url: `/ai/proposals/${id}/confirm`,
        method: "POST",
        headers: { "Idempotency-Key": idempotencyKey },
        body: { action_indices, preview_hash },
      }),
      invalidatesTags: [
        "orders",
        "order",
        "exceptions",
        "receipts",
        "inventory",
        "atp",
        "timeline",
        "audit",
      ],
    }),
    rejectProposal: builder.mutation<AiProposal, { id: number; idempotencyKey: string }>({
      query: ({ id, idempotencyKey }) => ({
        url: `/ai/proposals/${id}/reject`,
        method: "POST",
        headers: { "Idempotency-Key": idempotencyKey },
      }),
      invalidatesTags: ["orders", "audit"],
    }),
  }),
});

export interface ShortageInsightItem {
  sku_id: number;
  sku_code: string;
  sku_name: string;
  shortage_qty: number;
  projected_shortage_date: string | null;
  risk_level: string;
  causes: string[];
  affected_warehouses: string[];
  affected_orders: string[];
  recommended_actions: string[];
}

export interface ShortageInsightsResponse {
  insights: ShortageInsightItem[];
  advisory_only: boolean;
}

export const shortageInsightsApi = aiApi.injectEndpoints({
  endpoints: (build) => ({
    generateShortageInsights: build.mutation<ShortageInsightsResponse, number | void>({
      query: (skuId) => ({
        url:
          typeof skuId === "number"
            ? `/ai/shortage-insights?sku_id=${skuId}`
            : "/ai/shortage-insights",
        method: "POST",
      }),
    }),
  }),
});

export const { useGenerateShortageInsightsMutation } = shortageInsightsApi;

export const {
  useGetProposalsQuery,
  useCreateProposalMutation,
  usePreviewProposalMutation,
  useConfirmProposalMutation,
  useRejectProposalMutation,
} = aiApi;
