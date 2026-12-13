import { baseApi } from "../../app/baseApi";
import type { OrderDetail, OrderListResponse, Priority, ReassignPreview } from "../../types/api";

export interface OrdersQueryParams {
  q?: string;
  status?: string;
  priority?: string;
  exception_type?: string;
  date_field?: string;
  date_from?: string;
  date_to?: string;
  sort?: string;
  page?: number;
  page_size?: number;
}

export interface CreateOrderBody {
  order_number: string;
  customer_name: string;
  priority: Priority;
  requested_ship_date: string | null;
  preferred_location_id: number | null;
  lines: { sku_id: number; requested_qty: number; preferred_location_id: number | null }[];
}

export const ordersApi = baseApi.injectEndpoints({
  endpoints: (builder) => ({
    getOrders: builder.query<OrderListResponse, OrdersQueryParams>({
      query: (params) => {
        const sp = new URLSearchParams();
        Object.entries(params).forEach(([k, v]) => {
          if (v !== undefined && v !== "") sp.set(k, String(v));
        });
        return `/orders?${sp.toString()}`;
      },
      providesTags: ["orders"],
    }),
    getOrder: builder.query<OrderDetail, number | string>({
      query: (reference) =>
        typeof reference === "number"
          ? "/orders/" + reference
          : { url: "/orders/by-number", params: { number: reference } },
      providesTags: (order, _err, reference) =>
        order
          ? [{ type: "order", id: order.id }]
          : typeof reference === "number"
            ? [{ type: "order", id: reference }]
            : [],
    }),
    createOrder: builder.mutation<OrderDetail, { body: CreateOrderBody; idempotencyKey: string }>({
      query: ({ body, idempotencyKey }) => ({
        url: "/orders",
        method: "POST",
        body,
        headers: { "Idempotency-Key": idempotencyKey },
      }),
      invalidatesTags: ["orders"],
    }),
    updateOrder: builder.mutation<OrderDetail, { id: number; body: Record<string, unknown> }>({
      query: ({ id, body }) => ({ url: `/orders/${id}`, method: "PATCH", body }),
      invalidatesTags: (_r, _e, { id }) => ["orders", { type: "order", id }, "exceptions"],
    }),
    confirmOrder: builder.mutation<
      OrderDetail,
      { id: number; version: number; idempotencyKey: string }
    >({
      query: ({ id, version, idempotencyKey }) => ({
        url: `/orders/${id}/confirm`,
        method: "POST",
        body: { version },
        headers: { "Idempotency-Key": idempotencyKey },
      }),
      invalidatesTags: (_r, _e, { id }) => [
        "orders",
        { type: "order", id },
        "exceptions",
        "atp",
        "timeline",
        "audit",
      ],
    }),
    releaseOrder: builder.mutation<
      OrderDetail,
      { id: number; version: number; idempotencyKey: string }
    >({
      query: ({ id, version, idempotencyKey }) => ({
        url: `/orders/${id}/release`,
        method: "POST",
        body: { version },
        headers: { "Idempotency-Key": idempotencyKey },
      }),
      invalidatesTags: (_r, _e, { id }) => ["orders", { type: "order", id }, "audit"],
    }),
    shipOrder: builder.mutation<
      OrderDetail,
      { id: number; version: number; idempotencyKey: string }
    >({
      query: ({ id, version, idempotencyKey }) => ({
        url: `/orders/${id}/ship`,
        method: "POST",
        body: { version },
        headers: { "Idempotency-Key": idempotencyKey },
      }),
      invalidatesTags: (_r, _e, { id }) => [
        "orders",
        { type: "order", id },
        "inventory",
        "exceptions",
        "atp",
        "timeline",
        "audit",
      ],
    }),
    cancelOrder: builder.mutation<
      OrderDetail,
      { id: number; version: number; reason: string; idempotencyKey: string }
    >({
      query: ({ id, version, reason, idempotencyKey }) => ({
        url: `/orders/${id}/cancel`,
        method: "POST",
        body: { version, reason },
        headers: { "Idempotency-Key": idempotencyKey },
      }),
      invalidatesTags: (_r, _e, { id }) => [
        "orders",
        { type: "order", id },
        "exceptions",
        "atp",
        "timeline",
        "audit",
      ],
    }),
    splitShipment: builder.mutation<
      Record<string, unknown>,
      { order_id: number; order_version: number; reason: string; idempotencyKey: string }
    >({
      query: ({ idempotencyKey, ...body }) => ({
        url: "/actions/split-shipment",
        method: "POST",
        body,
        headers: { "Idempotency-Key": idempotencyKey },
      }),
      invalidatesTags: (_r, _e, { order_id }) => [
        "orders",
        { type: "order", id: order_id },
        "inventory",
        "exceptions",
        "atp",
        "timeline",
        "audit",
      ],
    }),
    reassignLocation: builder.mutation<
      { before: Record<string, unknown>; after: Record<string, unknown> },
      {
        order_id: number;
        order_version: number;
        line_id: number;
        location_id: number;
        reason: string;
        idempotencyKey: string;
      }
    >({
      query: ({ idempotencyKey, ...body }) => ({
        url: "/actions/reassign-location",
        method: "POST",
        body,
        headers: { "Idempotency-Key": idempotencyKey },
      }),
      invalidatesTags: (_r, _e, { order_id }) => [
        "orders",
        { type: "order", id: order_id },
        "exceptions",
        "atp",
        "timeline",
        "audit",
      ],
    }),
    overridePromisedDate: builder.mutation<
      Record<string, unknown>,
      {
        order_id: number;
        order_version: number;
        line_id: number;
        promised_date: string | null;
        reason: string;
        idempotencyKey: string;
      }
    >({
      query: ({ idempotencyKey, ...body }) => ({
        url: "/actions/override-promised-date",
        method: "POST",
        body,
        headers: { "Idempotency-Key": idempotencyKey },
      }),
      invalidatesTags: (_r, _e, { order_id }) => [
        "orders",
        { type: "order", id: order_id },
        "exceptions",
        "audit",
      ],
    }),
    addOrderLine: builder.mutation<
      OrderDetail,
      {
        orderId: number;
        body: {
          version: number;
          sku_id: number;
          requested_qty: number;
          preferred_location_id: number | null;
        };
        idempotencyKey: string;
      }
    >({
      query: ({ orderId, body, idempotencyKey }) => ({
        url: `/orders/${orderId}/lines`,
        method: "POST",
        body,
        headers: { "Idempotency-Key": idempotencyKey },
      }),
      invalidatesTags: (_r, _e, { orderId }) => [
        "orders",
        { type: "order", id: orderId },
        "exceptions",
        "atp",
        "timeline",
        "audit",
      ],
    }),
    updateOrderLine: builder.mutation<
      OrderDetail,
      { orderId: number; lineId: number; body: { version: number; requested_qty?: number } }
    >({
      query: ({ orderId, lineId, body }) => ({
        url: `/orders/${orderId}/lines/${lineId}`,
        method: "PATCH",
        body,
      }),
      invalidatesTags: (_r, _e, { orderId }) => [
        "orders",
        { type: "order", id: orderId },
        "exceptions",
        "atp",
        "timeline",
        "audit",
      ],
    }),
    deleteOrderLine: builder.mutation<
      OrderDetail,
      { orderId: number; lineId: number; version: number }
    >({
      query: ({ orderId, lineId, version }) => ({
        url: `/orders/${orderId}/lines/${lineId}?version=${version}`,
        method: "DELETE",
      }),
      invalidatesTags: (_r, _e, { orderId }) => [
        "orders",
        { type: "order", id: orderId },
        "exceptions",
        "atp",
        "timeline",
        "audit",
      ],
    }),
    getReassignPreview: builder.query<
      ReassignPreview,
      { orderId: number; lineId: number; locationId: number }
    >({
      query: ({ orderId, lineId, locationId }) =>
        `/orders/${orderId}/lines/${lineId}/reassign-preview?location_id=${locationId}`,
      providesTags: ["order", "inventory", "receipts"],
    }),
    generateCustomerMessage: builder.mutation<
      {
        order_id: number;
        order_number: string;
        customer_name: string;
        message: string;
        advisory_only: boolean;
      },
      number
    >({
      query: (orderId) => ({
        url: `/ai/orders/${orderId}/customer-message`,
        method: "POST",
      }),
    }),
    getOrderCommunications: builder.query<
      { id: number; order_id: number; message: string; created_by: string; created_at: string }[],
      number
    >({
      query: (orderId) => `/orders/${orderId}/communications`,
      providesTags: (_r, _e, orderId) => [{ type: "order", id: orderId }],
    }),
    saveOrderCommunication: builder.mutation<
      { id: number; order_id: number; message: string; created_by: string; created_at: string },
      { orderId: number; message: string }
    >({
      query: ({ orderId, message }) => ({
        url: `/orders/${orderId}/communications`,
        method: "POST",
        body: { message },
      }),
      invalidatesTags: (_r, _e, { orderId }) => [{ type: "order", id: orderId }, "audit"],
    }),
  }),
});

export const {
  useGetOrdersQuery,
  useGetOrderQuery,
  useCreateOrderMutation,
  useUpdateOrderMutation,
  useConfirmOrderMutation,
  useReleaseOrderMutation,
  useShipOrderMutation,
  useCancelOrderMutation,
  useSplitShipmentMutation,
  useReassignLocationMutation,
  useGetReassignPreviewQuery,
  useOverridePromisedDateMutation,
  useAddOrderLineMutation,
  useUpdateOrderLineMutation,
  useDeleteOrderLineMutation,
  useGenerateCustomerMessageMutation,
  useGetOrderCommunicationsQuery,
  useSaveOrderCommunicationMutation,
} = ordersApi;
