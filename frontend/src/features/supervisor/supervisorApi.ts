import { baseApi } from "../../app/baseApi";
import type { ExceptionType, Priority, Severity } from "../../types/api";

export interface SupervisorFilters {
  location_id?: number;
  sku_id?: number;
  severity?: Severity;
  min_risk?: number;
  priority?: Priority;
  date_from?: string;
  date_to?: string;
  issue_page?: number;
  issue_page_size?: number;
}

export interface LocationOption {
  id: number;
  name: string;
  code: string;
}
export interface SkuOption {
  id: number;
  name: string;
  sku_code: string;
  uom: string | null;
}
export interface Quantity {
  uom: string;
  qty: number;
}
export interface InventoryQuantity {
  uom: string;
  on_hand: number;
  reserved: number;
  unallocated: number;
}
export interface WarehouseSummary extends LocationOption {
  stocked_skus: number;
  inventory_by_uom: InventoryQuantity[];
  inbound_by_uom: Quantity[];
  outstanding_by_uom: Quantity[];
  backordered_by_uom: Quantity[];
  ready_full: number;
  ready_partial: number;
  delayed_receipts: number;
  canceled_receipts: number;
  exceptions_by_severity: Record<Severity, number>;
  highest_risk: number | null;
}

export interface SupervisorIssue {
  id: number;
  order_id: number;
  order_number: string;
  customer_name: string;
  sku_id: number;
  sku_code: string;
  product_name: string;
  location_id: number | null;
  warehouse_name: string | null;
  warehouse_code: string | null;
  severity: Severity;
  risk_score: number;
  type: ExceptionType;
  quantity: number | null;
  uom: string | null;
  requested_ship_date: string | null;
  promised_ship_date: string | null;
  first_detected_at: string;
  message: string;
  recommendation: string;
}

export interface SupervisorDashboardData {
  generated_at: string;
  filters: { locations: LocationOption[]; skus: SkuOption[] };
  kpis: {
    total_warehouses: number;
    active_orders: number;
    critical_exceptions: number;
    high_exceptions: number;
    affected_orders: number;
    backordered_by_uom: Quantity[];
    delayed_receipts: number;
    overdue_receipts: number;
    ready_orders: number;
    partially_shipped_orders: number;
    completed_shipments: number;
  };
  warehouse_rows: WarehouseSummary[];
  issues: { items: SupervisorIssue[]; total: number; page: number; page_size: number };
  charts: {
    exception_severity: (LocationOption & Record<Severity, number>)[];
    inventory: (LocationOption & InventoryQuantity)[];
    backordered_skus: {
      sku_id: number;
      sku_code: string;
      product_name: string;
      uom: string;
      qty: number;
    }[];
    fulfillment_status: { status: string; count: number }[];
    dispatch_readiness: { status: string; count: number }[];
    history: {
      date: string;
      uom: string;
      shipped_qty: number;
      inventory_in: number;
      inventory_out: number;
    }[];
  };
  unassigned: {
    outstanding_by_uom: Quantity[];
    backordered_by_uom: Quantity[];
    exceptions_by_severity: Record<Severity, number>;
  };
}

export type ReportPeriod = "daily" | "weekly" | "monthly" | "custom";

export interface ReportScope {
  period: ReportPeriod;
  date_from?: string;
  date_to?: string;
  location_id?: number;
}

export interface WarehouseReport {
  period: ReportPeriod;
  date_from: string;
  date_to: string;
  timezone: "Asia/Kolkata";
  generated_at: string;
  source: "gemini" | "openai" | "mock" | "rules";
  model: string | null;
  notice: string | null;
  snapshot: SupervisorDashboardData;
  evidence: {
    issues: {
      issue_id: number;
      explanation: string;
      evidence_refs: string[];
      links?: { label: string; path: string }[];
    }[];
    scope_notes: string[];
  };
  recommendations: {
    rank: number;
    urgency: Severity;
    risk_score: number;
    title: string;
    reason: string;
    tradeoff: string;
    issue_id: number | null;
  }[];
  executive_summary: string;
  inbound?: {
    received_count: number;
    canceled_count: number;
    received_by_uom: Quantity[];
    canceled_by_uom: Quantity[];
    receipts: {
      receipt_id: number;
      receipt_code: string;
      warehouse_id: number;
      warehouse_name: string;
      status: string;
      qty: number;
      uom: string;
      expected_at: string | null;
      happened_at: string | null;
      link: string;
    }[];
  };
}

const supervisorApi = baseApi.injectEndpoints({
  endpoints: (build) => ({
    generateWarehouseReport: build.mutation<
      WarehouseReport,
      ReportScope & { idempotencyKey: string }
    >({
      query: ({ idempotencyKey, ...body }) => ({
        url: "/supervisor/reports",
        method: "POST",
        body,
        headers: { "Idempotency-Key": idempotencyKey },
      }),
    }),
    getSupervisorDashboard: build.query<SupervisorDashboardData, SupervisorFilters>({
      query: (params) => ({ url: "/supervisor/dashboard", params }),
      providesTags: [
        "locations",
        "skus",
        "orders",
        "order",
        "inventory",
        "receipts",
        "timeline",
        "exceptions",
        "audit",
      ],
    }),
  }),
});

export const { useGetSupervisorDashboardQuery, useGenerateWarehouseReportMutation } = supervisorApi;
