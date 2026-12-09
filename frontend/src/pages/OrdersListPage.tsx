import { useState } from "react";
import { useSelector } from "react-redux";
import { Link, useSearchParams } from "react-router-dom";
import { DataTable, type Column } from "../components/DataTable";
import { FilterBar } from "../components/FilterBar";
import { FormField } from "../components/FormField";
import { StatusText } from "../components/StatusText";
import { ViewState } from "../components/ViewState";
import { selectIsPlanner } from "../features/auth/authSlice";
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
    render: (o) => <Link to={`/orders/${o.id}`}>{o.order_number}</Link>,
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
  { key: "risk", header: "Risk", align: "end", render: (o) => formatNumber(o.risk_score) },
  {
    key: "exceptions",
    header: "Exceptions",
    render: (o) => o.open_exception_types.join(", ") || "—",
  },
];

export function OrdersListPage() {
  const [sp, setSp] = useSearchParams();
  const isPlanner = useSelector(selectIsPlanner);
  const [createOpen, setCreateOpen] = useState(false);

  const qRaw = sp.get("q") ?? "";
  const q = useDebounce(qRaw, 300);
  const page = Number(sp.get("page") ?? "1");

  const { data, isLoading, isError, error, refetch } = useGetOrdersQuery({
    q: q || undefined,
    status: sp.get("status") ?? undefined,
    priority: sp.get("priority") ?? undefined,
    exception_type: sp.get("exception_type") ?? undefined,
    date_field: sp.get("date_field") ?? "created",
    date_from: sp.get("date_from") ?? undefined,
    date_to: sp.get("date_to") ?? undefined,
    sort: sp.get("sort") ?? "newest",
    page,
    page_size: 20,
  });

  const setParam = (key: string, val: string) => {
    const next = new URLSearchParams(sp);
    if (val) next.set(key, val);
    else next.delete(key);
    if (key !== "page") next.set("page", "1");
    setSp(next);
  };

  return (
    <div>
      <div className={styles.topRow}>
        <h1 className={styles.title}>Orders</h1>
        {isPlanner && (
          <button type="button" className={styles.newBtn} onClick={() => setCreateOpen(true)}>
            + New Order
          </button>
        )}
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
          <select
            id="f-status"
            value={sp.get("status") ?? ""}
            onChange={(e) => setParam("status", e.target.value)}
          >
            <option value="">All</option>
            {["DRAFT", "CONFIRMED", "FULFILLING", "PARTIALLY_SHIPPED", "SHIPPED", "CANCELED"].map(
              (s) => (
                <option key={s} value={s}>
                  {s}
                </option>
              ),
            )}
          </select>
        </FormField>
        <FormField id="f-priority" label="Priority">
          <select
            id="f-priority"
            value={sp.get("priority") ?? ""}
            onChange={(e) => setParam("priority", e.target.value)}
          >
            <option value="">All</option>
            <option value="HIGH">HIGH</option>
            <option value="MED">MED</option>
            <option value="LOW">LOW</option>
          </select>
        </FormField>
        <FormField id="f-exc" label="Exception Type">
          <select
            id="f-exc"
            value={sp.get("exception_type") ?? ""}
            onChange={(e) => setParam("exception_type", e.target.value)}
          >
            <option value="">All</option>
            <option value="BACKORDER">Backorder</option>
            <option value="LATE_PROMISE">Late Promise</option>
            <option value="DELAYED_RECEIPT">Delayed Receipt</option>
            <option value="CANCELED_RECEIPT">Canceled Receipt</option>
            <option value="HIGH_PRIORITY_SHORTAGE">High Priority Shortage</option>
          </select>
        </FormField>
        <FormField id="f-date-field" label="Date Field">
          <select
            id="f-date-field"
            value={sp.get("date_field") ?? "created"}
            onChange={(e) => setParam("date_field", e.target.value)}
          >
            <option value="created">Created Date</option>
            <option value="requested">Requested Ship Date</option>
            <option value="promised">Promised Ship Date</option>
          </select>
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
          <select
            id="f-sort"
            value={sp.get("sort") ?? "newest"}
            onChange={(e) => setParam("sort", e.target.value)}
          >
            <option value="newest">Newest</option>
            <option value="oldest">Oldest</option>
            <option value="promised_date">Earliest Promised</option>
            <option value="risk">Highest Risk</option>
          </select>
        </FormField>
        <button type="button" onClick={() => setSp(new URLSearchParams())}>
          Clear Filters
        </button>
      </FilterBar>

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
