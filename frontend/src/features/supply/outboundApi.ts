import { baseApi } from "../../app/baseApi";
import type { OrderStatus, Priority } from "../../types/api";

export type DispatchReadiness = "READY_FULL" | "READY_PARTIAL" | "WAITING_FOR_STOCK";
export type ShipmentProgress = "NOT_SHIPPED" | "PARTIALLY_SHIPPED" | "SHIPPED";

export interface OutboundLine {
  id: number;
  sku_id: number;
  sku_code: string;
  product_name: string;
  requested_qty: number;
  ready_qty: number;
  shipped_qty: number;
  remaining_qty: number;
  warehouse_id: number | null;
  warehouse_code: string | null;
  warehouse_name: string | null;
  promised_ship_date: string | null;
  warehouses: { id: number; code: string; name: string; ready_qty: number }[];
}

export interface OutboundOrder {
  id: number;
  order_number: string;
  customer_name: string;
  priority: Priority;
  status: OrderStatus;
  version: number;
  promised_ship_date: string | null;
  readiness: DispatchReadiness | null;
  progress: ShipmentProgress;
  requested_qty: number;
  ready_qty: number;
  shipped_qty: number;
  remaining_qty: number;
  lines: OutboundLine[];
}

export interface OutboundSummary {
  ready_full: number;
  ready_partial: number;
  partially_shipped: number;
  shipped: number;
  total_ready_qty: number;
}

export interface OutboundShipment {
  id: number;
  order_id: number;
  order_number: string;
  customer_name: string;
  priority: Priority;
  progress: ShipmentProgress;
  line_id: number;
  sku_code: string;
  product_name: string;
  warehouse_id: number;
  warehouse_code: string;
  warehouse_name: string;
  qty: number;
  shipped_at: string;
  actor: string;
  reason: string | null;
  action_type: string | null;
  shipment_type: "FULL" | "PARTIAL" | null;
}

interface Page {
  total: number;
  page: number;
  page_size: number;
}

export interface CommonOutboundFilters {
  q?: string;
  sku_id?: number;
  location_id?: number;
  priority?: Priority;
  progress?: ShipmentProgress;
  page?: number;
}

export const outboundApi = baseApi.injectEndpoints({
  endpoints: (build) => ({
    getOutbound: build.query<
      Page & { summary: OutboundSummary; orders: OutboundOrder[] },
      CommonOutboundFilters & { readiness?: DispatchReadiness }
    >({
      query: (params) => ({ url: "/outbound", params }),
      providesTags: ["orders", "order", "inventory", "receipts", "timeline"],
    }),
    getOutboundShipments: build.query<
      Page & { shipments: OutboundShipment[] },
      CommonOutboundFilters & { order_id?: number; date_from?: string; date_to?: string }
    >({
      query: (params) => ({ url: "/outbound/shipments", params }),
      providesTags: ["audit", "orders"],
    }),
  }),
});

export const { useGetOutboundQuery, useGetOutboundShipmentsQuery } = outboundApi;
