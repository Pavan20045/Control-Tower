import { Link } from "react-router-dom";
import type { Column } from "../../components/DataTable";
import { StatusText } from "../../components/StatusText";
import { formatDateOnly, formatDateTime, formatNumber } from "../../utils/format";
import { orderDetailPath } from "../orders/orderPaths";
import { statusLabel } from "./chartUtils";
import type { SupervisorIssue } from "./supervisorApi";
import styles from "./SupervisorDashboard.module.css";
export const issueColumns: Column<SupervisorIssue>[] = [
  {
    key: "risk",
    header: "Risk / Severity",
    render: (issue) => (
      <div className={styles.riskCell}>
        <strong className={issue.severity === "CRITICAL" ? styles.critical : undefined}>
          {formatNumber(issue.risk_score)}
        </strong>
        <StatusText value={issue.severity} />
      </div>
    ),
  },
  {
    key: "order",
    header: "Order / Customer",
    render: (issue) => (
      <div className={styles.tableStack}>
        <Link to={orderDetailPath(issue.order_number)}>{issue.order_number}</Link>
        <span>{issue.customer_name}</span>
      </div>
    ),
  },
  {
    key: "sku",
    header: "SKU / Product",
    render: (issue) => (
      <div className={styles.tableStack}>
        <strong>{issue.sku_code}</strong>
        <span>{issue.product_name}</span>
      </div>
    ),
  },
  {
    key: "warehouse",
    header: "Affected Warehouse",
    render: (issue) =>
      issue.warehouse_name && issue.warehouse_code
        ? issue.warehouse_name + " (" + issue.warehouse_code + ")"
        : "Unassigned",
  },
  {
    key: "problem",
    header: "Exception / Problem",
    render: (issue) => (
      <div className={styles.issueText}>
        <strong>{statusLabel(issue.type)}</strong>
        <span>{issue.message}</span>
      </div>
    ),
  },
  {
    key: "quantity",
    header: "Affected Quantity",
    align: "end",
    render: (issue) =>
      issue.quantity === null
        ? "—"
        : formatNumber(issue.quantity) + (issue.uom ? " " + issue.uom : ""),
  },
  {
    key: "dates",
    header: "Requested / Promised",
    render: (issue) => (
      <div className={styles.tableStack}>
        <span>Requested: {formatDateOnly(issue.requested_ship_date)}</span>
        <span>Promised: {formatDateOnly(issue.promised_ship_date)}</span>
      </div>
    ),
  },
  {
    key: "first",
    header: "First Detected",
    render: (issue) => formatDateTime(issue.first_detected_at),
  },
  {
    key: "actions",
    header: "Recommended Next Action",
    render: (issue) => (
      <div className={styles.issueText}>
        <span>{issue.recommendation}</span>
        <div className={styles.links}>
          <Link to={orderDetailPath(issue.order_number)}>View Order</Link>
          <Link to={"/exceptions?status=all&exception_id=" + issue.id}>View Exception</Link>
        </div>
      </div>
    ),
  },
];
