export type Role = "planner" | "support" | "supervisor" | "guest";
export type Priority = "HIGH" | "MED" | "LOW";
export type OrderStatus =
  "DRAFT" | "CONFIRMED" | "FULFILLING" | "PARTIALLY_SHIPPED" | "SHIPPED" | "CANCELED";
export type ExceptionType =
  "LATE_PROMISE" | "BACKORDER" | "DELAYED_RECEIPT" | "CANCELED_RECEIPT" | "HIGH_PRIORITY_SHORTAGE";
export type Severity = "CRITICAL" | "HIGH" | "MEDIUM" | "LOW";
export type SourceType = "ON_HAND" | "RECEIPT";
export type TimelineKind = "ON_HAND" | "RECEIPT" | "ALLOCATION" | "BACKORDER";

export interface ApiErrorBody {
  error: {
    code: string;
    message: string;
    details: Record<string, unknown> | null;
    request_id: string | null;
  };
}

export interface Sku {
  id: number;
  sku_code: string;
  name: string;
  unit_of_measure: string | null;
  lead_time_days: number;
  version: number;
}

export interface Location {
  id: number;
  code: string;
  name: string;
  timezone: string;
  version: number;
}

export interface OrderListItem {
  id: number;
  order_number: string;
  customer_name: string;
  priority: Priority;
  status: OrderStatus;
  requested_ship_date: string | null;
  promised_date: string | null;
  risk_score: number;
  open_exception_types: ExceptionType[];
  version: number;
  created_at: string;
}

export interface OrderListResponse {
  items: OrderListItem[];
  total: number;
  page: number;
  page_size: number;
}

export interface LinePlan {
  planned_location_id: number | null;
  allocated_qty: number;
  backordered_qty: number;
  promised_ship_date: string | null;
  promise_reason: string;
  is_preview: boolean;
}

export interface Allocation {
  id: number;
  location_id: number;
  source_type: SourceType;
  receipt_id: number | null;
  qty: number;
  available_date: string;
}

export interface Shipment {
  id: number;
  location_id: number;
  qty: number;
  shipped_at: string;
  actor: string;
}

export interface LineException {
  id: number;
  exception_type: ExceptionType;
  severity: Severity;
  risk_score: number;
  message: string;
  first_detected_at: string;
}

export interface OrderLineDetail {
  id: number;
  sku_id: number;
  requested_qty: number;
  shipped_qty: number;
  preferred_location_id: number | null;
  manual_promised_date: string | null;
  manual_override_reason: string | null;
  effective_promise: string | null;
  canceled_at: string | null;
  plan: LinePlan | null;
  allocations: Allocation[];
  shipments: Shipment[];
  open_exceptions: LineException[];
}

export interface OrderDetail {
  id: number;
  order_number: string;
  customer_name: string;
  priority: Priority;
  status: OrderStatus;
  requested_ship_date: string | null;
  preferred_location_id: number | null;
  confirmed_at: string | null;
  canceled_at: string | null;
  cancel_reason: string | null;
  version: number;
  created_at: string;
  updated_at: string;
  order_risk: number;
  lines: OrderLineDetail[];
}

export interface TimelineEvent {
  date: string | null;
  kind: TimelineKind;
  location_id: number | null;
  qty: number;
  reference: string;
  status: string;
  running_balance: number;
}

export type ReceiptStatus = "PLANNED" | "IN_TRANSIT" | "RECEIVED" | "CANCELED";

export interface InventoryBalance {
  id: number;
  sku_id: number;
  location_id: number;
  on_hand_qty: number;
  version: number;
  updated_at: string;
}

export interface Receipt {
  id: number;
  receipt_code: string;
  sku_id: number;
  location_id: number;
  quantity: number;
  expected_arrival_time: string;
  original_expected_arrival_time: string;
  status: ReceiptStatus;
  received_at: string | null;
  canceled_at: string | null;
  version: number;
  created_at: string;
  updated_at: string;
}

export interface ExceptionItem {
  id: number;
  order_id: number;
  order_number: string;
  customer_name: string;
  line_id: number;
  sku_code: string;
  type: ExceptionType;
  severity: Severity;
  risk_score: number;
  message: string;
  first_detected_at: string;
  resolved_at: string | null;
}

export interface ExceptionSummaryHeader {
  order_number: string;
  customer_name: string;
  priority: Priority;
  status: OrderStatus;
  products: string[];
}

export interface ExceptionSummaryLine {
  sku_code: string;
  product_name: string;
  requested_qty: number;
  shipped_qty: number;
  remaining_qty: number;
  on_hand_allocated_qty: number;
  inbound_allocated_qty: number;
  total_allocated_qty: number;
  backordered_qty: number;
  on_hand_pct: number;
  inbound_pct: number;
  backordered_pct: number;
  planned_location: string;
  receipt_codes: string[];
  expected_arrival_dates: string[];
  requested_ship_date: string | null;
  calculated_promised_ship_date: string;
  effective_promised_ship_date: string;
  manual_override_reason: string | null;
}

export interface ExceptionSummaryActiveException {
  type: string;
  label: string;
  severity: string;
  message: string;
}

export interface StructuredRecommendation {
  title: string;
  explanation: string;
  expected_benefit: string;
  limitations: string;
  category: "EXECUTABLE" | "NEEDS_INFO" | "ADVISORY_ONLY" | "UNAVAILABLE";
  action_type: string | null;
  params: Record<string, unknown>;
  missing_fields: string[];
  unavailable_reason: string | null;
}

export interface ExceptionSummary {
  what_happened: string;
  current_plan: string;
  next_best_actions: string[];
  header?: ExceptionSummaryHeader;
  fulfillment_lines?: ExceptionSummaryLine[];
  active_exceptions?: ExceptionSummaryActiveException[];
  recommendations?: StructuredRecommendation[];
}

export interface AuditLogItem {
  id: number;
  request_id: string;
  actor: string;
  role: string;
  action: string;
  entity_type: string;
  entity_id: number;
  before_json: Record<string, unknown> | null;
  after_json: Record<string, unknown> | null;
  reason: string | null;
  created_at: string;
  entity_label?: string | null;
  activity_label?: string | null;
  summary?: string | null;
  related_link?: string | null;
}

export type ProposalStatus = "PENDING" | "APPLIED" | "REJECTED";

export interface AiProposalAction {
  type: string;
  receipt_code?: string | null;
  order_number?: string | null;
  sku_code?: string | null;
  location_code?: string | null;
  days?: number | null;
  date?: string | null;
  confidence: number;
  explanation: string;
  applicable: boolean;
  reason_unapplicable: string | null;
}

export interface AiProposalPreviewItem {
  line_id: number;
  before: Record<string, unknown> | null;
  after: Record<string, unknown> | null;
}

export interface AiProposal {
  id: number;
  interaction_id: number;
  status: ProposalStatus;
  actions: AiProposalAction[];
  selected_indices: number[];
  entity_versions: Record<string, number>;
  preview: AiProposalPreviewItem[];
  preview_hash?: string;
  created_by: string;
  created_at: string;
  decided_by: string | null;
  decided_at: string | null;
}

export interface ReassignPreviewReceipt {
  receipt_code: string;
  expected_arrival_date: string;
  quantity: number;
}

export interface ReassignPreview {
  location_code: string;
  location_name: string;
  requested_qty: number;
  physical_on_hand_qty: number;
  reserved_for_other_orders_qty: number;
  unallocated_on_hand_qty: number;
  incoming_qty: number;
  receipts: ReassignPreviewReceipt[];
  immediate_allocatable_qty: number;
  inbound_allocatable_qty: number;
  projected_allocated_qty: number;
  projected_backordered_qty: number;
  projected_promised_ship_date: string | null;
}
