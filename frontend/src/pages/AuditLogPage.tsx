import { useSelector } from "react-redux";
import { SignInNotice } from "../features/auth/ReviewerAccess";
import { selectIsGuest } from "../features/auth/authSlice";
import { Fragment, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { useGetAuditLogsQuery } from "../features/audit/auditApi";
import { FilterBar } from "../components/FilterBar";
import { FormField } from "../components/FormField";
import { ViewState } from "../components/ViewState";
import type { AuditLogItem } from "../types/api";
import { parseApiError } from "../utils/errors";
import { BUSINESS_TIME_ZONE, parseApiInstant } from "../utils/format";
import styles from "./AuditLogPage.module.css";

const ENTITY_OPTIONS = [
  { value: "", label: "All Entities" },
  { value: "order", label: "Order" },
  { value: "receipt", label: "Receipt" },
  { value: "sku", label: "SKU" },
  { value: "location", label: "Location" },
  { value: "order_line", label: "Order Line" },
  { value: "ai_proposal", label: "AI Proposal" },
];

const ACTION_OPTIONS = [
  { value: "", label: "All Activities" },
  { value: "ORDER_CREATE", label: "Order Created" },
  { value: "ORDER_CONFIRM", label: "Order Confirmed" },
  { value: "ORDER_RELEASE", label: "Order Released" },
  { value: "ORDER_SHIP", label: "Order Shipped" },
  { value: "ORDER_CANCEL", label: "Order Canceled" },
  { value: "INVENTORY_ADJUST", label: "Inventory Adjusted" },
  { value: "RECEIPT_CREATE", label: "Receipt Created" },
  { value: "RECEIPT_UPDATE", label: "Receipt Updated" },
  { value: "RECEIPT_RECEIVE", label: "Receipt Received" },
  { value: "RECEIPT_CANCEL", label: "Receipt Canceled" },
  { value: "ACTION_EXPEDITE_RECEIPT", label: "Receipt Expedited" },
  { value: "ACTION_REASSIGN_LOCATION", label: "Fulfillment Location Reassigned" },
  { value: "ACTION_OVERRIDE_PROMISED_DATE", label: "Promised Date Overridden" },
  { value: "ACTION_SPLIT_SHIPMENT", label: "Partial Shipment Recorded" },
  { value: "AI_PROPOSAL_CONFIRM", label: "AI Proposal Approved" },
  { value: "LOCATION_CREATE", label: "Location Created" },
  { value: "LOCATION_UPDATE", label: "Location Updated" },
  { value: "ORDER_COMMUNICATION_SAVE", label: "Order Communication Saved" },
  { value: "ORDER_LINE_ADD", label: "Order Line Added" },
  { value: "ORDER_LINE_DELETE", label: "Order Line Deleted" },
  { value: "ORDER_LINE_UPDATE", label: "Order Line Updated" },
  { value: "ORDER_STATUS_CHANGE", label: "Order Status Changed" },
  { value: "ORDER_UPDATE", label: "Order Updated" },
  { value: "PO_CREATE", label: "Purchase Order Created" },
  { value: "PO_STATUS_CHANGE", label: "Purchase Order Status Changed" },
  { value: "RECEIPT_IN_TRANSIT", label: "Receipt Marked In Transit" },
  { value: "SKU_CREATE", label: "SKU Created" },
  { value: "SKU_UPDATE", label: "SKU Updated" },
  { value: "SUPPLIER_CREATE", label: "Supplier Created" },
  { value: "SUPPLIER_UPDATE", label: "Supplier Updated" },
];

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

function formatDateParts(iso: string): { date: string; time: string } {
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

function activityBadgeClass(action: string): string {
  if (action.startsWith("AI_")) return `${styles.badge} ${styles.badgeAi}`;
  if (action.includes("RECEIPT")) return `${styles.badge} ${styles.badgeReceipt}`;
  if (action.includes("INVENTORY")) return `${styles.badge} ${styles.badgeInventory}`;
  return `${styles.badge} ${styles.badgeOrder}`;
}

interface ShipmentAuditLine {
  sku_code: string;
  product_name: string;
  warehouse_code: string;
  warehouse_name: string;
  shipped_qty: number;
  previous_shipped_qty: number;
  new_shipped_qty: number;
  remaining_qty: number;
}

function readShipmentLines(payload: Record<string, unknown> | null): ShipmentAuditLine[] {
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

function buildDiffRows(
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

export function AuditLogPage() {
  const isGuest = useSelector(selectIsGuest);
  const [searchParams, setSearchParams] = useSearchParams();
  const [expandedId, setExpandedId] = useState<number | null>(null);
  const [showUnchanged, setShowUnchanged] = useState(false);

  const entityType = searchParams.get("entity_type") ?? "";
  const action = searchParams.get("action") ?? "";
  const actor = searchParams.get("actor") ?? "";
  const role = searchParams.get("role") ?? "";
  const sort = searchParams.get("sort") ?? "newest";
  const page = Math.max(1, Number(searchParams.get("page") ?? "1") || 1);

  const auditQuery = useGetAuditLogsQuery(
    {
      entity_type: entityType || undefined,
      action: action || undefined,
      actor: actor || undefined,
      role: role || undefined,
      sort,
      page,
      page_size: 20,
    },
    { skip: isGuest },
  );

  function updateParam(key: string, value: string) {
    const next = new URLSearchParams(searchParams);
    if (value) next.set(key, value);
    else next.delete(key);
    if (key !== "page") next.set("page", "1");
    setSearchParams(next);
  }

  const rows = auditQuery.data ?? [];

  const viewState = auditQuery.isLoading
    ? ({ status: "loading" } as const)
    : auditQuery.isError
      ? ({
          status: "error",
          message: parseApiError(auditQuery.error).message,
          onRetry: auditQuery.refetch,
        } as const)
      : rows.length === 0
        ? ({ status: "empty", title: "No audit logs found." } as const)
        : ({
            status: "ready",
            children: (
              <div className={styles.tableCard}>
                <div className={styles.tableWrap}>
                  <table className={styles.table}>
                    <thead>
                      <tr>
                        <th>Date &amp; Time</th>
                        <th>Performed By</th>
                        <th>Activity</th>
                        <th>Affected Entity</th>
                        <th>Reason</th>
                        <th>Details</th>
                      </tr>
                    </thead>
                    <tbody>
                      {rows.map((a: AuditLogItem) => {
                        const isExpanded = expandedId === a.id;
                        const dt = formatDateParts(a.created_at);
                        const shipmentLines = isExpanded ? readShipmentLines(a.after_json) : [];
                        const diffRows = isExpanded
                          ? buildDiffRows(a.before_json, a.after_json, showUnchanged).filter(
                              (row) => shipmentLines.length === 0 || row.key !== "shipment_lines",
                            )
                          : [];
                        const isAdverse = a.action.includes("CANCEL");
                        return (
                          <Fragment key={a.id}>
                            <tr className={styles.row}>
                              <td>
                                <div className={styles.dateMain}>{dt.date}</div>
                                <div className={styles.timeSub}>{dt.time}</div>
                              </td>
                              <td>
                                <div className={styles.actorCell}>
                                  <span>{a.actor === "seed" ? "System Seed" : a.actor}</span>
                                  <span
                                    className={`${styles.badge} ${
                                      a.actor === "seed" ? styles.badgeSystem : styles.badgePlanner
                                    }`}
                                  >
                                    {a.actor === "seed" ? "System" : a.role}
                                  </span>
                                </div>
                              </td>
                              <td>
                                <span className={activityBadgeClass(a.action)}>
                                  {a.activity_label ?? a.action}
                                </span>
                              </td>
                              <td>{a.entity_label ?? `${a.entity_type} #${a.entity_id}`}</td>
                              <td className={styles.reasonCell}>{a.reason ?? "Not provided"}</td>
                              <td>
                                <button
                                  type="button"
                                  className={styles.detailsBtn}
                                  onClick={() => setExpandedId(isExpanded ? null : a.id)}
                                >
                                  {isExpanded ? "Hide Details" : "View Details"}
                                </button>
                              </td>
                            </tr>
                            {isExpanded && (
                              <tr>
                                <td colSpan={6} className={styles.expandedCell}>
                                  <div className={styles.expandedPanel}>
                                    <div className={styles.overviewGrid}>
                                      <div>
                                        <strong>Activity:</strong> {a.activity_label ?? a.action}
                                      </div>
                                      <div>
                                        <strong>Entity:</strong>{" "}
                                        {a.entity_label ?? `${a.entity_type} #${a.entity_id}`}
                                      </div>
                                      <div>
                                        <strong>Timestamp:</strong> {dt.date}, {dt.time}
                                      </div>
                                      <div>
                                        <strong>Reason:</strong> {a.reason ?? "Not provided"}
                                      </div>
                                      <div>
                                        <strong>Summary:</strong>{" "}
                                        {a.summary ?? a.activity_label ?? a.action}
                                      </div>
                                      {a.related_link && (
                                        <div>
                                          <Link to={a.related_link}>
                                            View{" "}
                                            {a.entity_label ?? `${a.entity_type} #${a.entity_id}`} →
                                          </Link>
                                        </div>
                                      )}
                                    </div>
                                    {shipmentLines.length > 0 && (
                                      <div>
                                        <strong>Recorded dispatch</strong>
                                        <div className={styles.tableWrap}>
                                          <table className={styles.diffTable}>
                                            <caption>Shipment quantities</caption>
                                            <thead>
                                              <tr>
                                                <th scope="col">Product</th>
                                                <th scope="col">Warehouse</th>
                                                <th scope="col">Dispatched</th>
                                                <th scope="col">Shipped before</th>
                                                <th scope="col">Shipped after</th>
                                                <th scope="col">Outstanding</th>
                                              </tr>
                                            </thead>
                                            <tbody>
                                              {shipmentLines.map((line, index) => (
                                                <tr
                                                  key={
                                                    line.sku_code +
                                                    ":" +
                                                    line.warehouse_code +
                                                    ":" +
                                                    index
                                                  }
                                                >
                                                  <td>
                                                    {line.product_name} ({line.sku_code})
                                                  </td>
                                                  <td>
                                                    {line.warehouse_name} ({line.warehouse_code})
                                                  </td>
                                                  <td>{line.shipped_qty}</td>
                                                  <td>{line.previous_shipped_qty}</td>
                                                  <td>{line.new_shipped_qty}</td>
                                                  <td>{line.remaining_qty}</td>
                                                </tr>
                                              ))}
                                            </tbody>
                                          </table>
                                        </div>
                                      </div>
                                    )}
                                    <div>
                                      <div
                                        style={{
                                          display: "flex",
                                          justifyContent: "space-between",
                                          alignItems: "center",
                                          marginBottom: "0.35rem",
                                        }}
                                      >
                                        <strong>Changes Made</strong>
                                        <label style={{ fontSize: "0.85rem" }}>
                                          <input
                                            type="checkbox"
                                            checked={showUnchanged}
                                            onChange={(e) => setShowUnchanged(e.target.checked)}
                                          />{" "}
                                          Show Unchanged Fields
                                        </label>
                                      </div>
                                      {diffRows.length === 0 ? (
                                        <p style={{ margin: 0 }}>No field changes recorded.</p>
                                      ) : (
                                        <table className={styles.diffTable}>
                                          <thead>
                                            <tr>
                                              <th>Field</th>
                                              <th>Previous Value</th>
                                              <th>Updated Value</th>
                                            </tr>
                                          </thead>
                                          <tbody>
                                            {diffRows.map((d) => (
                                              <tr key={d.field}>
                                                <td>{d.field}</td>
                                                <td className={styles.prevCell}>{d.prev}</td>
                                                <td
                                                  className={
                                                    d.changed && isAdverse
                                                      ? styles.nextCellAdverse
                                                      : d.changed
                                                        ? styles.nextCell
                                                        : ""
                                                  }
                                                >
                                                  {d.next}
                                                </td>
                                              </tr>
                                            ))}
                                          </tbody>
                                        </table>
                                      )}
                                    </div>
                                    <details className={styles.techAccordion}>
                                      <summary className={styles.techSummary}>
                                        Technical Details
                                      </summary>
                                      <div className={styles.techGrid}>
                                        <div className={styles.techCard}>
                                          <strong>Before</strong>
                                          {a.before_json &&
                                          Object.keys(a.before_json).length > 0 ? (
                                            <div className={styles.techKvList}>
                                              {Object.entries(a.before_json).map(([k, v]) => (
                                                <div key={k} className={styles.techKvRow}>
                                                  <span className={styles.techKvKey}>{k}</span>
                                                  <span className={styles.techKvVal}>
                                                    {v === null || v === undefined
                                                      ? "null"
                                                      : typeof v === "object"
                                                        ? JSON.stringify(v)
                                                        : String(v)}
                                                  </span>
                                                </div>
                                              ))}
                                            </div>
                                          ) : (
                                            <p className={styles.timeSub}>No prior payload</p>
                                          )}
                                        </div>
                                        <div className={styles.techCard}>
                                          <strong>After</strong>
                                          {a.after_json && Object.keys(a.after_json).length > 0 ? (
                                            <div className={styles.techKvList}>
                                              {Object.entries(a.after_json).map(([k, v]) => (
                                                <div key={k} className={styles.techKvRow}>
                                                  <span className={styles.techKvKey}>{k}</span>
                                                  <span className={styles.techKvVal}>
                                                    {v === null || v === undefined
                                                      ? "null"
                                                      : typeof v === "object"
                                                        ? JSON.stringify(v)
                                                        : String(v)}
                                                  </span>
                                                </div>
                                              ))}
                                            </div>
                                          ) : (
                                            <p className={styles.timeSub}>No updated payload</p>
                                          )}
                                        </div>
                                      </div>
                                    </details>
                                  </div>
                                </td>
                              </tr>
                            )}
                          </Fragment>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
              </div>
            ),
          } as const);

  return (
    <section className={styles.page}>
      <header className={styles.header}>
        <h1 className={styles.title}>Audit Log</h1>
        <p className={styles.subtitle}>
          Track operational changes, planner actions and AI-approved updates.
        </p>
      </header>
      <div className={styles.filterCard}>
        <FilterBar>
          <FormField label="Entity Type" id="audit-entity-type">
            <select
              id="audit-entity-type"
              value={entityType}
              onChange={(e) => updateParam("entity_type", e.target.value)}
            >
              {ENTITY_OPTIONS.map((o) => (
                <option key={o.value} value={o.value}>
                  {o.label}
                </option>
              ))}
            </select>
          </FormField>
          <FormField label="Activity Type" id="audit-action">
            <select
              id="audit-action"
              value={action}
              onChange={(e) => updateParam("action", e.target.value)}
            >
              {ACTION_OPTIONS.map((o) => (
                <option key={o.value} value={o.value}>
                  {o.label}
                </option>
              ))}
            </select>
          </FormField>
          <FormField label="Performed By" id="audit-actor">
            <input
              id="audit-actor"
              value={actor}
              onChange={(e) => updateParam("actor", e.target.value)}
              placeholder="e.g. planner, seed"
            />
          </FormField>
          <FormField label="Role" id="audit-role">
            <select
              id="audit-role"
              value={role}
              onChange={(e) => updateParam("role", e.target.value)}
            >
              <option value="">All</option>
              <option value="planner">planner</option>
              <option value="support">support</option>
              <option value="supervisor">supervisor</option>
            </select>
          </FormField>
          <FormField label="Sort" id="audit-sort">
            <select
              id="audit-sort"
              value={sort}
              onChange={(e) => updateParam("sort", e.target.value)}
            >
              <option value="newest">Newest first</option>
              <option value="oldest">Oldest first</option>
            </select>
          </FormField>
          <div className={styles.filterActions}>
            <button
              type="button"
              className={styles.clearBtn}
              onClick={() => setSearchParams(new URLSearchParams())}
            >
              Clear Filters
            </button>
          </div>
        </FilterBar>
      </div>
      {isGuest ? (
        <SignInNotice>Sign in to view the audit trail and change details.</SignInNotice>
      ) : (
        <ViewState state={viewState} />
      )}
      <div className={styles.pagination}>
        <button
          type="button"
          disabled={page <= 1}
          onClick={() => updateParam("page", String(page - 1))}
        >
          Previous
        </button>
        <span>Page {page}</span>
        <button
          type="button"
          disabled={rows.length < 20}
          onClick={() => updateParam("page", String(page + 1))}
        >
          Next
        </button>
      </div>
    </section>
  );
}
