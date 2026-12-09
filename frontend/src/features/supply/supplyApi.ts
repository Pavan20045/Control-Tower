import { baseApi } from "../../app/baseApi";
import type { InventoryBalance, Receipt, ReceiptStatus } from "../../types/api";

export const supplyApi = baseApi.injectEndpoints({
  endpoints: (builder) => ({
    getInventory: builder.query<InventoryBalance[], { sku_id?: number; location_id?: number }>({
      query: ({ sku_id, location_id }) => {
        const sp = new URLSearchParams();
        if (sku_id) sp.set("sku_id", String(sku_id));
        if (location_id) sp.set("location_id", String(location_id));
        const qs = sp.toString();
        return qs ? `/inventory?${qs}` : "/inventory";
      },
      providesTags: ["inventory"],
    }),
    adjustInventory: builder.mutation<
      InventoryBalance,
      {
        body: {
          sku_id: number;
          location_id: number;
          delta_qty: number;
          reason: string;
          version: number;
        };
        idempotencyKey: string;
      }
    >({
      query: ({ body, idempotencyKey }) => ({
        url: "/inventory/adjust",
        method: "POST",
        body,
        headers: { "Idempotency-Key": idempotencyKey },
      }),
      invalidatesTags: ["inventory", "orders", "order", "exceptions", "atp", "timeline", "audit"],
    }),
    getReceipts: builder.query<Receipt[], { sku_id?: number; status?: ReceiptStatus }>({
      query: ({ sku_id, status }) => {
        const sp = new URLSearchParams();
        if (sku_id) sp.set("sku_id", String(sku_id));
        if (status) sp.set("status", status);
        const qs = sp.toString();
        return qs ? `/receipts?${qs}` : "/receipts";
      },
      providesTags: ["receipts"],
    }),
    createReceipt: builder.mutation<
      Receipt,
      {
        body: {
          receipt_code: string;
          sku_id: number;
          location_id: number;
          quantity: number;
          expected_arrival_time: string;
        };
        idempotencyKey: string;
      }
    >({
      query: ({ body, idempotencyKey }) => ({
        url: "/receipts",
        method: "POST",
        body,
        headers: { "Idempotency-Key": idempotencyKey },
      }),
      invalidatesTags: ["receipts", "orders", "order", "exceptions", "atp", "timeline", "audit"],
    }),
    updateReceipt: builder.mutation<
      Receipt,
      {
        id: number;
        body: {
          quantity?: number;
          expected_arrival_time?: string;
          reason: string;
          version: number;
        };
      }
    >({
      query: ({ id, body }) => ({ url: `/receipts/${id}`, method: "PATCH", body }),
      invalidatesTags: ["receipts", "orders", "order", "exceptions", "atp", "timeline", "audit"],
    }),
    shipInTransit: builder.mutation<
      Receipt,
      { id: number; version: number; idempotencyKey: string }
    >({
      query: ({ id, version, idempotencyKey }) => ({
        url: `/receipts/${id}/ship-in-transit`,
        method: "POST",
        body: { version },
        headers: { "Idempotency-Key": idempotencyKey },
      }),
      invalidatesTags: ["receipts", "audit"],
    }),
    receiveReceipt: builder.mutation<
      Receipt,
      { id: number; version: number; idempotencyKey: string }
    >({
      query: ({ id, version, idempotencyKey }) => ({
        url: `/receipts/${id}/receive`,
        method: "POST",
        body: { version },
        headers: { "Idempotency-Key": idempotencyKey },
      }),
      invalidatesTags: [
        "receipts",
        "inventory",
        "orders",
        "order",
        "exceptions",
        "atp",
        "timeline",
        "audit",
      ],
    }),
    cancelReceipt: builder.mutation<
      Receipt,
      { id: number; version: number; reason: string; idempotencyKey: string }
    >({
      query: ({ id, version, reason, idempotencyKey }) => ({
        url: `/receipts/${id}/cancel`,
        method: "POST",
        body: { version, reason },
        headers: { "Idempotency-Key": idempotencyKey },
      }),
      invalidatesTags: ["receipts", "orders", "order", "exceptions", "atp", "timeline", "audit"],
    }),
  }),
});

export const {
  useGetInventoryQuery,
  useAdjustInventoryMutation,
  useGetReceiptsQuery,
  useCreateReceiptMutation,
  useUpdateReceiptMutation,
  useShipInTransitMutation,
  useReceiveReceiptMutation,
  useCancelReceiptMutation,
} = supplyApi;
