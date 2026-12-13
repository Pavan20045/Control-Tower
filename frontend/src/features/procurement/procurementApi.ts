import { baseApi } from "../../app/baseApi";
import { receiptPlanningTags } from "../../app/planningCacheTags";

export type PurchaseOrderStatus =
  | "DRAFT"
  | "APPROVED"
  | "ORDERED"
  | "SUPPLIER_CONFIRMED"
  | "IN_TRANSIT"
  | "PARTIALLY_RECEIVED"
  | "RECEIVED"
  | "CANCELED";

export interface SupplierSku {
  id: number;
  sku_id: number;
  lead_time_days: number;
}

export interface Supplier {
  id: number;
  code: string;
  name: string;
  contact_email: string | null;
  contact_phone: string | null;
  version: number;
  sku_links: SupplierSku[];
  created_at: string;
  updated_at: string;
}

export interface PurchaseOrderLine {
  id: number;
  sku_id: number;
  location_id: number;
  ordered_qty: number;
  received_qty: number;
  confirmed_qty?: number | null;
  remaining_qty?: number;
  expected_arrival_time: string;
  receipt_id: number | null;
}

export interface PurchaseOrder {
  id: number;
  po_number: string;
  supplier_id: number;
  status: PurchaseOrderStatus;
  notes: string | null;
  cancellation_reason?: string | null;
  version: number;
  lines: PurchaseOrderLine[];
  created_at: string;
  updated_at: string;
}

export interface PurchaseOrderDecision {
  reason?: string;
  lines?: { line_id: number; confirmed_qty: number; expected_arrival_time: string }[];
}

export const procurementApi = baseApi.injectEndpoints({
  endpoints: (builder) => ({
    getSuppliers: builder.query<Supplier[], { q?: string }>({
      query: (params) => ({ url: "/suppliers", params }),
      providesTags: ["inventory"],
    }),
    createSupplier: builder.mutation<
      Supplier,
      {
        code: string;
        name: string;
        contact_email?: string;
        contact_phone?: string;
        idempotencyKey: string;
      }
    >({
      query: ({ idempotencyKey, ...body }) => ({
        url: "/suppliers",
        method: "POST",
        headers: { "Idempotency-Key": idempotencyKey },
        body,
      }),
      invalidatesTags: ["inventory", "audit"],
    }),
    getPurchaseOrders: builder.query<PurchaseOrder[], { status?: string; q?: string }>({
      query: (params) => ({ url: "/purchase-orders", params }),
      providesTags: ["receipts", "inventory"],
    }),
    getNextPoNumber: builder.query<{ po_number: string }, void>({
      query: () => "/purchase-orders/next-number",
      providesTags: ["receipts"],
    }),
    createPurchaseOrder: builder.mutation<
      PurchaseOrder,
      {
        po_number?: string;
        supplier_id: number;
        notes?: string;
        lines: {
          sku_id: number;
          location_id: number;
          ordered_qty: number;
          expected_arrival_time: string;
        }[];
        idempotencyKey: string;
      }
    >({
      query: ({ idempotencyKey, ...body }) => ({
        url: "/purchase-orders",
        method: "POST",
        headers: { "Idempotency-Key": idempotencyKey },
        body,
      }),
      invalidatesTags: ["receipts", "audit"],
    }),
    transitionPurchaseOrder: builder.mutation<
      PurchaseOrder,
      {
        id: number;
        action: "approve" | "order" | "confirm" | "cancel";
        version: number;
        reason?: string;
        confirmed_qty?: number;
        expected_arrival_time?: string;
        idempotencyKey: string;
      } & PurchaseOrderDecision
    >({
      query: ({
        id,
        action,
        version,
        reason,
        lines,
        confirmed_qty,
        expected_arrival_time,
        idempotencyKey,
      }) => ({
        url: `/purchase-orders/${id}/${action}`,
        method: "POST",
        headers: { "Idempotency-Key": idempotencyKey },
        body: { version, reason, lines, confirmed_qty, expected_arrival_time },
      }),
      invalidatesTags: (_result, _error, { action }) =>
        action === "confirm" || action === "cancel" ? receiptPlanningTags : ["receipts", "audit"],
    }),
  }),
});

export const {
  useGetSuppliersQuery,
  useCreateSupplierMutation,
  useGetNextPoNumberQuery,
  useGetPurchaseOrdersQuery,
  useCreatePurchaseOrderMutation,
  useTransitionPurchaseOrderMutation,
} = procurementApi;
