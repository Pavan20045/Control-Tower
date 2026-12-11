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

export const {
  useGetProposalsQuery,
  useCreateProposalMutation,
  usePreviewProposalMutation,
  useConfirmProposalMutation,
  useRejectProposalMutation,
} = aiApi;
