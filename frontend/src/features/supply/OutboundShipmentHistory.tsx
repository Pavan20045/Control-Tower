import { useState, type RefObject } from "react";
import { Link } from "react-router-dom";
import { DataTable, type Column } from "../../components/DataTable";
import { FilterBar } from "../../components/FilterBar";
import { FormField } from "../../components/FormField";
import { ViewState } from "../../components/ViewState";
import { useReviewerSignIn } from "../auth/ReviewerAccess";
import { orderDetailPath } from "../orders/orderPaths";
import { parseApiError } from "../../utils/errors";
import { formatDateTime, formatNumber } from "../../utils/format";
import {
  type CommonOutboundFilters,
  type OutboundOrder,
  type OutboundShipment,
  useGetOutboundShipmentsQuery,
} from "./outboundApi";
import styles from "./OutboundTab.module.css";

export function OutboundPagination({
  label,
  page,
  pageSize,
  total,
  onChange,
}: {
  label: string;
  page: number;
  pageSize: number;
  total: number;
  onChange: (page: number) => void;
}) {
  const pages = Math.max(1, Math.ceil(total / pageSize));
  return (
    <nav className={styles.pager} aria-label={label}>
      <button type="button" disabled={page <= 1} onClick={() => onChange(page - 1)}>
        Previous
      </button>
      <span>
        Page {page} of {pages} · {formatNumber(total)} results
      </span>
      <button type="button" disabled={page >= pages} onClick={() => onChange(page + 1)}>
        Next
      </button>
    </nav>
  );
}

const columns: Column<OutboundShipment>[] = [
  {
    key: "order",
    header: "Order Number",
    render: (s) => <Link to={orderDetailPath(s.order_number)}>{s.order_number}</Link>,
  },
  {
    key: "product",
    header: "SKU and Product Name",
    render: (s) => s.sku_code + " · " + s.product_name,
  },
  { key: "quantity", header: "Quantity Shipped", align: "end", render: (s) => formatNumber(s.qty) },
  {
    key: "warehouse",
    header: "Dispatch Warehouse",
    render: (s) => s.warehouse_name + " (" + s.warehouse_code + ")",
  },
  {
    key: "date",
    header: "Shipment Date and Time (IST)",
    render: (s) => formatDateTime(s.shipped_at),
  },
  {
    key: "type",
    header: "Shipment Type",
    render: (s) =>
      s.shipment_type === "FULL"
        ? "Full Shipment"
        : s.shipment_type === "PARTIAL"
          ? "Partial Shipment"
          : "Not recorded",
  },
  { key: "actor", header: "Actor", render: (s) => s.actor },
  { key: "reason", header: "Reason", render: (s) => s.reason ?? "Not recorded" },
];

export function OutboundShipmentHistory({
  filters,
  order,
  isGuest,
  headingRef,
  clearOrder,
}: {
  filters: CommonOutboundFilters;
  order: Pick<OutboundOrder, "id" | "order_number"> | null;
  isGuest: boolean;
  headingRef: RefObject<HTMLHeadingElement>;
  clearOrder: () => void;
}) {
  const [from, setFrom] = useState("");
  const [to, setTo] = useState("");
  const [pagination, setPagination] = useState({ scope: "", page: 1 });
  const signIn = useReviewerSignIn();
  const invalidDates = Boolean(from && to && from > to);
  const args = {
    ...(order ? {} : filters),
    order_id: order?.id,
    date_from: from || undefined,
    date_to: to || undefined,
  };
  const scope = JSON.stringify(args);
  const page = pagination.scope === scope ? pagination.page : 1;
  const history = useGetOutboundShipmentsQuery(
    { ...args, page },
    {
      skip: isGuest || invalidDates,
      refetchOnMountOrArgChange: true,
    },
  );
  const data = history.currentData;
  return (
    <section aria-labelledby="outbound-history-heading">
      <h2 tabIndex={-1} ref={headingRef} id="outbound-history-heading">
        Shipment History
      </h2>
      {order && (
        <p className={styles.orderFocus}>
          Showing shipments for {order.order_number}.
          <button type="button" onClick={clearOrder}>
            Show all orders
          </button>
        </p>
      )}
      {isGuest ? (
        <p>
          Shipment history is available to signed-in reviewers.{" "}
          <button type="button" onClick={() => signIn()}>
            Sign in
          </button>
        </p>
      ) : (
        <>
          <p className={styles.hint}>
            Completed dispatches only. Date filters use IST and apply to this history, not the
            outbound queue.
          </p>
          <FilterBar>
            <FormField id="shipments-from" label="Shipment date from">
              <input
                id="shipments-from"
                type="date"
                value={from}
                onChange={(e) => setFrom(e.target.value)}
              />
            </FormField>
            <FormField id="shipments-to" label="Shipment date to">
              <input
                id="shipments-to"
                type="date"
                value={to}
                onChange={(e) => setTo(e.target.value)}
              />
            </FormField>
            {(from || to) && (
              <button
                type="button"
                onClick={() => {
                  setFrom("");
                  setTo("");
                }}
              >
                Clear dates
              </button>
            )}
          </FilterBar>
          {invalidDates ? (
            <p role="alert">The start date must be on or before the end date.</p>
          ) : history.isError ? (
            <ViewState
              state={{
                status: "error",
                message: parseApiError(history.error).message,
                onRetry: history.refetch,
              }}
            />
          ) : !data ? (
            <ViewState state={{ status: "loading", label: "Loading shipment history…" }} />
          ) : data.shipments.length ? (
            <DataTable
              caption="Completed outbound shipments"
              rows={data.shipments}
              columns={columns}
              getRowKey={(s) => s.id}
            />
          ) : (
            <ViewState state={{ status: "empty", title: "No shipments match these filters." }} />
          )}
          {!invalidDates && data && (data.total > data.page_size || page > 1) && (
            <OutboundPagination
              label="Shipment history pages"
              page={page}
              pageSize={data.page_size}
              total={data.total}
              onChange={(next) => setPagination({ scope, page: next })}
            />
          )}
        </>
      )}
    </section>
  );
}
