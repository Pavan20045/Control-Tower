import { BUSINESS_TIME_ZONE, parseApiInstant } from "../../utils/format";

const FIELD_LABELS: Record<string, string> = {
  status: "Status",
  expected_arrival_time: "Expected Arrival",
  preferred_location_id: "Preferred Warehouse",
  promised_date: "Promised Ship Date",
  manual_promised_date: "Effective Promised Date",
  on_hand_qty: "On-Hand Quantity",
  requested_qty: "Requested Quantity",
  shipped_qty: "Shipped Quantity",
  order_number: "Order Number",
  shipped_total: "Total Shipped",
  remaining_total: "Outstanding Quantity",
};

const STATUS_LABELS: Record<string, string> = {
  DRAFT: "Draft",
  CONFIRMED: "Confirmed",
  FULFILLING: "Fulfilling",
  PARTIALLY_SHIPPED: "Partially Shipped",
  SHIPPED: "Shipped",
  CANCELED: "Canceled",
  PLANNED: "Planned",
  IN_TRANSIT: "In Transit",
  RECEIVED: "Received",
};

export function formatDateParts(iso: string): { date: string; time: string } {
  const d = parseApiInstant(iso);
  if (!d) return { date: "-", time: "-" };
  return {
    date: new Intl.DateTimeFormat("en-GB", {
      day: "2-digit",
      month: "short",
      year: "numeric",
      timeZone: BUSINESS_TIME_ZONE,
    }).format(d),
    time:
      new Intl.DateTimeFormat("en-US", {
        hour: "2-digit",
        minute: "2-digit",
        hour12: true,
        timeZone: BUSINESS_TIME_ZONE,
      }).format(d) + " IST",
  };
}

function formatVal(val: unknown, present: boolean): string {
  if (!present) return "Not recorded";
  if (val === null || val === undefined) return "Not specified";
  if (typeof val === "string" && val in STATUS_LABELS) return STATUS_LABELS[val];
  if (typeof val === "string" && /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}/.test(val)) {
    const dt = formatDateParts(val);
    return `${dt.date}, ${dt.time}`;
  }
  if (typeof val === "object") return JSON.stringify(val);
  return String(val);
}

export interface ShipmentAuditLine {
  sku_code: string;
  product_name: string;
  warehouse_code: string;
  warehouse_name: string;
  shipped_qty: number;
  previous_shipped_qty: number;
  new_shipped_qty: number;
  remaining_qty: number;
}

export function readShipmentLines(payload: Record<string, unknown> | null): ShipmentAuditLine[] {
  const lines = payload?.shipment_lines;
  if (!Array.isArray(lines)) return [];
  return lines.filter(
    (line): line is ShipmentAuditLine =>
      line !== null &&
      typeof line === "object" &&
      ["sku_code", "product_name", "warehouse_code", "warehouse_name"].every(
        (key) => typeof line[key] === "string",
      ) &&
      ["shipped_qty", "previous_shipped_qty", "new_shipped_qty", "remaining_qty"].every(
        (key) => typeof line[key] === "number",
      ),
  );
}

export function buildDiffRows(
  before: Record<string, unknown> | null,
  after: Record<string, unknown> | null,
  showUnchanged: boolean,
) {
  const keys = Array.from(new Set([...Object.keys(before ?? {}), ...Object.keys(after ?? {})]));
  return keys
    .map((k) => {
      const prevPresent = Boolean(before && k in before);
      const nextPresent = Boolean(after && k in after);
      const prev = before?.[k];
      const next = after?.[k];
      const changed = JSON.stringify(prev) !== JSON.stringify(next);
      return {
        key: k,
        field: FIELD_LABELS[k] ?? k.replace(/_/g, " "),
        prev: formatVal(prev, prevPresent),
        next: formatVal(next, nextPresent),
        changed,
      };
    })
    .filter((r) => showUnchanged || r.changed);
}
