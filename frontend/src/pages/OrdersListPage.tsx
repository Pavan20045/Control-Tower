import { orderDetailPath } from "../features/orders/orderPaths";
import { useState } from "react";
import { useSelector } from "react-redux";
import { Link, useSearchParams } from "react-router-dom";
import { DataTable, type Column } from "../components/DataTable";
import { FilterBar } from "../components/FilterBar";
import { FormField } from "../components/FormField";
import { Select } from "../components/Select";
import { StatusText } from "../components/StatusText";
import { ViewState } from "../components/ViewState";
import { useReviewerSignIn } from "../features/auth/ReviewerAccess";
import { selectIsGuest, selectIsPlanner } from "../features/auth/authSlice";
import { useGetDashboardCountsQuery } from "../features/dashboard/dashboardApi";
import { CreateOrderDialog } from "../features/orders/CreateOrderDialog";
import { useGetOrdersQuery } from "../features/orders/ordersApi";
import { useDebounce } from "../hooks/useDebounce";
import type { OrderListItem } from "../types/api";
import { parseApiError } from "../utils/errors";
import { formatDateOnly, formatNumber, formatPlural } from "../utils/format";
import styles from "./OrdersListPage.module.css";

const COLUMNS: Column<OrderListItem>[] = [
  {
    key: "order_number",
    header: "Order #",
    render: (o) => (
      <Link to={orderDetailPath(o.order_number)} className={styles.orderLink}>
        {o.order_number}
      </Link>
    ),
  },
  { key: "customer", header: "Customer", render: (o) => o.customer_name },
  { key: "priority", header: "Priority", render: (o) => <StatusText value={o.priority} /> },
  { key: "status", header: "Status", render: (o) => <StatusText value={o.status} /> },
  {
    key: "requested",
    header: "Requested",
    render: (o) => formatDateOnly(o.requested_ship_date),
  },
  { key: "promised", header: "Promised", render: (o) => formatDateOnly(o.promised_date) },
  {
    key: "risk",
    header: "Risk",
    align: "end",
    render: (o) => (
      <span
        className={`${styles.riskBadge} ${
          o.risk_score >= 70
            ? styles.riskHigh
            : o.risk_score >= 30
              ? styles.riskMed
              : styles.riskLow
        }`}
      >
        {formatNumber(o.risk_score)}
      </span>
    ),
  },
  {
    key: "exceptions",
    header: "Exceptions",
    render: (o) => o.open_exception_types.join(", ") || "—",
  },
];

export function OrdersListPage() {
  const [sp, setSp] = useSearchParams();
  const isPlanner = useSelector(selectIsPlanner);
  const isGuest = useSelector(selectIsGuest);
  const signIn = useReviewerSignIn();
  const [createOpen, setCreateOpen] = useState(false);

  const qRaw = sp.get("q") ?? "";
  const q = useDebounce(qRaw, 300);
  const page = Number(sp.get("page") ?? "1");

  const dateFrom = sp.get("date_from") ?? undefined;
  const dateTo = sp.get("date_to") ?? undefined;
  const dateRangeInvalid = Boolean(dateFrom && dateTo && dateFrom > dateTo);

  const { data, isLoading, isError, error, refetch } = useGetOrdersQuery(
    {
      q: q || undefined,
      status: sp.get("status") ?? undefined,
      priority: sp.get("priority") ?? undefined,
      exception_type: sp.get("exception_type") ?? undefined,
      date_field: sp.get("date_field") ?? "created",
      date_from: dateRangeInvalid ? undefined : dateFrom,
      date_to: dateRangeInvalid ? undefined : dateTo,
      sort: sp.get("sort") ?? "newest",
      page,
      page_size: 20,
    },
    { skip: dateRangeInvalid },
  );

  const setParam = (key: string, val: string) => {
    const next = new URLSearchParams(sp);
    if (val) next.set(key, val);
    else next.delete(key);
    if (key !== "page") next.set("page", "1");
    setSp(next);
  };

  const countsQuery = useGetDashboardCountsQuery();
  const counts = countsQuery.data;
  const countLabel = (value: number | undefined) =>
    value === undefined ? "—" : formatNumber(value);

  return (
    <div className={styles.page}>
      <div className={styles.hero}>
        <div>
          <div className={styles.eyebrow}>FULFILLMENT MANAGEMENT</div>
          <h1 className={styles.title}>Orders</h1>
          <p className={styles.subtitle}>
            Manage customer demand, fulfillment commitments and shipment progress.
          </p>
        </div>
        {(isPlanner || isGuest) && (
          <button
            type="button"
            className={styles.newBtn}
            onClick={isGuest ? signIn : () => setCreateOpen(true)}
          >
            + Create Order
          </button>
        )}
      </div>

      {countsQuery.isError && (
        <ViewState
          state={{
            status: "error",
            message: "Could not load order totals.",
            onRetry: countsQuery.refetch,
          }}
        />
      )}
      <div className={styles.kpiGrid}>
        <div className={styles.kpiCard}>
          <div className={styles.kpiLabel}>Total orders</div>
          <div className={styles.kpiVal}>{countLabel(counts?.total_orders)}</div>
        </div>
        <div className={styles.kpiCard}>
          <div className={styles.kpiLabel}>Active orders</div>
          <div className={styles.kpiVal}>{countLabel(counts?.active_orders)}</div>
        </div>
        <div className={styles.kpiCard}>
          <div className={styles.kpiLabel}>Draft orders</div>
          <div className={styles.kpiVal}>{countLabel(counts?.order_status_counts?.DRAFT)}</div>
        </div>
        <div className={styles.kpiCard}>
          <div className={styles.kpiLabel}>Shipped orders</div>
          <div className={styles.kpiVal}>{countLabel(counts?.order_status_counts?.SHIPPED)}</div>
        </div>
      </div>

      <FilterBar>
        <FormField id="f-q" label="Search">
          <input
            id="f-q"
            type="search"
            value={qRaw}
            onChange={(e) => setParam("q", e.target.value)}
          />
        </FormField>
        <FormField id="f-status" label="Status">
          <Select
            id="f-status"
            value={sp.get("status") ?? ""}
            onChange={(val) => setParam("status", val)}
            options={[
              { value: "", label: "All" },
              { value: "DRAFT", label: "Draft" },
              { value: "CONFIRMED", label: "Confirmed" },
              { value: "FULFILLING", label: "Fulfilling" },
              { value: "PARTIALLY_SHIPPED", label: "Partially Shipped" },
              { value: "SHIPPED", label: "Shipped" },
              { value: "CANCELED", label: "Canceled" },
            ]}
          />
        </FormField>
        <FormField id="f-priority" label="Priority">
          <Select
            id="f-priority"
            value={sp.get("priority") ?? ""}
            onChange={(val) => setParam("priority", val)}
            options={[
              { value: "", label: "All" },
              { value: "HIGH", label: "High" },
              { value: "MED", label: "Medium" },
              { value: "LOW", label: "Low" },
            ]}
          />
        </FormField>
        <FormField id="f-exc" label="Exception Type">
          <Select
            id="f-exc"
            value={sp.get("exception_type") ?? ""}
            onChange={(val) => setParam("exception_type", val)}
            options={[
              { value: "", label: "All" },
              { value: "BACKORDER", label: "Backorder" },
              { value: "LATE_PROMISE", label: "Late Promise" },
              { value: "DELAYED_RECEIPT", label: "Delayed Receipt" },
              { value: "CANCELED_RECEIPT", label: "Canceled Receipt" },
              { value: "HIGH_PRIORITY_SHORTAGE", label: "High Priority Shortage" },
            ]}
          />
        </FormField>
        <FormField id="f-date-field" label="Date Field">
          <Select
            id="f-date-field"
            value={sp.get("date_field") ?? "created"}
            onChange={(val) => setParam("date_field", val)}
            options={[
              { value: "created", label: "Created Date" },
              { value: "requested", label: "Requested Ship Date" },
              { value: "promised", label: "Promised Ship Date" },
            ]}
          />
        </FormField>
        <FormField id="f-date-from" label="From Date">
          <input
            id="f-date-from"
            type="date"
            value={sp.get("date_from") ?? ""}
            onChange={(e) => setParam("date_from", e.target.value)}
          />
        </FormField>
        <FormField id="f-date-to" label="To Date">
          <input
            id="f-date-to"
            type="date"
            value={sp.get("date_to") ?? ""}
            onChange={(e) => setParam("date_to", e.target.value)}
          />
        </FormField>
        <FormField id="f-sort" label="Sort">
          <Select
            id="f-sort"
            value={sp.get("sort") ?? "newest"}
            onChange={(val) => setParam("sort", val)}
            options={[
              { value: "newest", label: "Newest" },
              { value: "oldest", label: "Oldest" },
              { value: "promised_date", label: "Earliest Promised" },
              { value: "risk", label: "Highest Risk" },
            ]}
          />
        </FormField>
        <button type="button" onClick={() => setSp(new URLSearchParams())}>
          Clear Filters
        </button>
      </FilterBar>

      {dateRangeInvalid && (
        <p role="alert" style={{ color: "var(--color-danger, #dc2626)", margin: "0 0 0.75rem" }}>
          From Date cannot exceed To Date.
        </p>
      )}
      {isLoading && <ViewState state={{ status: "loading", label: "Loading orders..." }} />}
      {isError && (
        <ViewState
          state={{ status: "error", message: parseApiError(error).message, onRetry: refetch }}
        />
      )}
      {!isLoading && !isError && data && data.items.length === 0 && (
        <ViewState
          state={{
            status: "empty",
            title: "No orders found",
            description: "Adjust filters or create an order.",
          }}
        />
      )}
      {!isLoading && !isError && data && data.items.length > 0 && (
        <ViewState
          state={{
            status: "ready",
            children: (
              <>
                <DataTable rows={data.items} columns={COLUMNS} getRowKey={(o) => o.id} />
                <div className={styles.pager}>
                  <span>{formatPlural(data.total, "order", "orders")}</span>
                  <div className={styles.pagerBtns}>
                    <button
                      type="button"
                      disabled={page <= 1}
                      onClick={() => setParam("page", String(page - 1))}
                    >
                      Previous
                    </button>
                    <span>Page {page}</span>
                    <button
                      type="button"
                      disabled={page * 20 >= data.total}
                      onClick={() => setParam("page", String(page + 1))}
                    >
                      Next
                    </button>
                  </div>
                </div>
              </>
            ),
          }}
        />
      )}

      <CreateOrderDialog open={createOpen} onClose={() => setCreateOpen(false)} />
    </div>
  );
}
