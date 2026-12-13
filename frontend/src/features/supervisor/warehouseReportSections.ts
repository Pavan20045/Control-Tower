import { formatDateOnly, formatDateTime, formatNumber } from "../../utils/format";
import { orderDetailPath } from "../orders/orderPaths";
import { statusLabel } from "./chartUtils";
import type { LocationOption, Quantity, SupervisorIssue, WarehouseReport } from "./supervisorApi";

export const REPORT_TITLE = "AI Warehouse Intelligence Report";
export type ReportLink = { label: string; path: string };
export type ReportEntry = { title?: string; lines: string[]; links?: ReportLink[] };
export type ReportSection = { title: string; entries: ReportEntry[] };

function quantities(values: Quantity[]) {
  return values.map(({ uom, qty }) => `${formatNumber(qty)} ${uom}`).join(", ") || "None";
}

const named = (location: LocationOption) => `${location.name} (${location.code})`;
const metrics = (items: [string, number][]) =>
  items.map(([label, value]) => `${label}: ${formatNumber(value)}`).join(" | ");

function isAppPath(path: string) {
  return (
    /^\/(orders|exceptions|locations|skus|supply)(?:[/?#]|$)/.test(path) && !path.includes("\\")
  );
}

function issueLinks(issue: SupervisorIssue): ReportLink[] {
  return [
    { label: `View order ${issue.order_number}`, path: orderDetailPath(issue.order_number) },
    {
      label: `View exception #${issue.id}`,
      path: `/exceptions?status=all&exception_id=${issue.id}`,
    },
  ];
}

const fallback = (entries: ReportEntry[], message: string) =>
  entries.length ? entries : [{ lines: [message] }];

function getIssueMap(report: WarehouseReport) {
  return new Map(report.snapshot.issues.items.map((issue) => [issue.id, issue]));
}

function executiveSection(report: WarehouseReport): ReportSection {
  const { kpis } = report.snapshot;
  const { evidence } = report;
  return {
    title: "Executive Summary",
    entries: [
      {
        title: "System facts",
        lines: [
          metrics([
            ["Warehouses", kpis.total_warehouses],
            ["Active orders", kpis.active_orders],
            ["Affected orders", kpis.affected_orders],
          ]),
          metrics([
            ["Critical exceptions", kpis.critical_exceptions],
            ["High exceptions", kpis.high_exceptions],
          ]),
          ...evidence.scope_notes,
        ],
      },
      { title: "Advisory interpretation", lines: [report.executive_summary] },
    ],
  };
}

function attentionSection(report: WarehouseReport): ReportSection {
  const { issues } = report.snapshot;
  return {
    title: "Immediate Attention Required",
    entries: fallback(
      issues.items.map((issue) => ({
        title: `${issue.order_number} · ${issue.customer_name} · ${issue.sku_code} ${issue.product_name}`,
        lines: [
          `${statusLabel(issue.severity)} · Risk ${issue.risk_score} · ${statusLabel(issue.type)}`,
          `Warehouse: ${issue.warehouse_name && issue.warehouse_code ? `${issue.warehouse_name} (${issue.warehouse_code})` : "Unassigned"} · Affected quantity: ${issue.quantity === null ? "Not recorded" : [formatNumber(issue.quantity), issue.uom].filter(Boolean).join(" ")}`,
          `Requested: ${formatDateOnly(issue.requested_ship_date)} · Promised: ${formatDateOnly(issue.promised_ship_date)} · First detected: ${formatDateTime(issue.first_detected_at)}`,
          issue.message,
        ],
        links: issueLinks(issue),
      })),
      "No immediate issues were returned for this scope.",
    ),
  };
}

function performanceSection(report: WarehouseReport): ReportSection {
  const warehouses = report.snapshot.warehouse_rows;
  return {
    title: "Warehouse Performance",
    entries: fallback(
      warehouses.map((item) => ({
        title: named(item),
        lines: [
          metrics([
            ["Stocked SKUs", item.stocked_skus],
            ["Fully ready orders", item.ready_full],
            ["Partially ready orders", item.ready_partial],
          ]),
          metrics([
            ["Critical exceptions", item.exceptions_by_severity.CRITICAL],
            ["High exceptions", item.exceptions_by_severity.HIGH],
            ["Medium exceptions", item.exceptions_by_severity.MEDIUM],
            ["Low exceptions", item.exceptions_by_severity.LOW],
          ]),
          `Highest risk: ${item.highest_risk ?? "No open issue"} · Outstanding: ${quantities(item.outstanding_by_uom)} · Backordered: ${quantities(item.backordered_by_uom)}`,
        ],
        links: [{ label: `View warehouse ${item.code}`, path: `/locations/${item.id}` }],
      })),
      "No warehouses were returned for this scope.",
    ),
  };
}

function inventorySection(report: WarehouseReport): ReportSection {
  const { warehouse_rows: warehouses, charts, kpis } = report.snapshot;
  const { snapshot } = report;
  return {
    title: "Inventory and Supply Risks",
    entries: [
      {
        lines: [
          `Current backorders: ${quantities(kpis.backordered_by_uom)}`,
          `Unassigned outstanding demand: ${quantities(snapshot.unassigned.outstanding_by_uom)} · Unassigned backorders: ${quantities(snapshot.unassigned.backordered_by_uom)}`,
        ],
        links: [{ label: "View inventory", path: "/supply" }],
      },
      ...warehouses.flatMap((item) =>
        item.inventory_by_uom.map((stock) => ({
          title: `${named(item)} · ${stock.uom}`,
          lines: [
            metrics([
              ["On hand", stock.on_hand],
              ["Physically reserved", stock.reserved],
              ["Unallocated", stock.unallocated],
            ]),
          ],
        })),
      ),
      ...charts.backordered_skus.map((sku) => ({
        title: `${sku.sku_code} · ${sku.product_name}`,
        lines: [`Backordered: ${formatNumber(sku.qty)} ${sku.uom}`],
        links: [{ label: `View SKU ${sku.sku_code}`, path: `/skus/${sku.sku_id}` }],
      })),
    ],
  };
}

function inboundSection(report: WarehouseReport): ReportSection {
  const { warehouse_rows: warehouses, kpis } = report.snapshot;
  const { inbound } = report;
  return {
    title: "Inbound Supply Performance",
    entries: [
      {
        lines: [
          metrics([
            ["Delayed receipts", kpis.delayed_receipts],
            ["Overdue receipts", kpis.overdue_receipts],
          ]),
          "Delayed and overdue counts can overlap.",
        ],
        links: [{ label: "View inbound receipts", path: "/supply?tab=receipts" }],
      },
      ...(inbound
        ? [
            {
              lines: [
                `Received: ${inbound.received_count} records · ${quantities(inbound.received_by_uom)}`,
                `Canceled: ${inbound.canceled_count} records · ${quantities(inbound.canceled_by_uom)}`,
              ],
            },
            ...inbound.receipts.map((receipt) => ({
              title: `${receipt.receipt_code} · ${receipt.warehouse_name}`,
              lines: [
                `${statusLabel(receipt.status)} · ${formatNumber(receipt.qty)} ${receipt.uom}`,
                `Expected: ${formatDateTime(receipt.expected_at)} · Event: ${formatDateTime(receipt.happened_at)}`,
              ],
              links: isAppPath(receipt.link)
                ? [{ label: `View receipt ${receipt.receipt_code}`, path: receipt.link }]
                : [],
            })),
          ]
        : []),
      ...warehouses.map((item) => ({
        title: named(item),
        lines: [
          `Inbound quantity: ${quantities(item.inbound_by_uom)}`,
          metrics([
            ["Delayed or overdue", item.delayed_receipts],
            ["Canceled", item.canceled_receipts],
          ]),
        ],
      })),
    ],
  };
}

function outboundSection(report: WarehouseReport): ReportSection {
  const { kpis, charts } = report.snapshot;
  return {
    title: "Outbound and Fulfillment Performance",
    entries: [
      {
        lines: [
          metrics([
            ["Ready orders", kpis.ready_orders],
            ["Partially shipped orders", kpis.partially_shipped_orders],
            ["Completed shipment records", kpis.completed_shipments],
          ]),
          ...(charts.dispatch_readiness.length
            ? [
                `Dispatch readiness — ${metrics(charts.dispatch_readiness.map(({ status, count }) => [statusLabel(status), count]))}`,
              ]
            : []),
          ...(charts.fulfillment_status.length
            ? [
                `Fulfillment status — ${metrics(charts.fulfillment_status.map(({ status, count }) => [statusLabel(status), count]))}`,
              ]
            : []),
        ],
        links: [{ label: "View outbound management", path: "/supply?tab=outbound" }],
      },
    ],
  };
}

function analysisSection(report: WarehouseReport): ReportSection {
  const { evidence } = report;
  const issueById = getIssueMap(report);
  return {
    title: "Root Cause Analysis",
    entries: fallback(
      evidence.issues.map(({ issue_id, explanation, evidence_refs, links }) => {
        const issue = issueById.get(issue_id);
        return {
          title: issue
            ? `${issue.order_number} · ${issue.sku_code} · ${statusLabel(issue.type)}`
            : `Exception #${issue_id}`,
          lines: [
            explanation,
            ...(evidence_refs.length ? [`Evidence: ${evidence_refs.join(", ")}`] : []),
          ],
          links: links?.length
            ? links.filter(({ path }) => isAppPath(path))
            : issue
              ? issueLinks(issue)
              : undefined,
        };
      }),
      "No grounded root cause was identified for this scope.",
    ),
  };
}

function actionsSection(report: WarehouseReport): ReportSection {
  const { recommendations } = report;
  const issueById = getIssueMap(report);
  return {
    title: "Recommended Corrective Actions",
    entries: fallback(
      recommendations.map(({ rank, title, reason, tradeoff, issue_id, urgency, risk_score }) => {
        const issue = issue_id === null ? undefined : issueById.get(issue_id);
        return {
          title: `${rank}. ${title}`,
          lines: [
            `Urgency: ${statusLabel(urgency)} · Risk ${risk_score}`,
            `Why: ${reason}`,
            `Trade-off: ${tradeoff}`,
          ],
          links: issue ? issueLinks(issue) : undefined,
        };
      }),
      "No corrective actions are recommended for this scope.",
    ),
  };
}

export function reportSections(report: WarehouseReport): ReportSection[] {
  return [
    executiveSection(report),
    attentionSection(report),
    performanceSection(report),
    inventorySection(report),
    inboundSection(report),
    outboundSection(report),
    analysisSection(report),
    actionsSection(report),
  ];
}
