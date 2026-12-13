import { useDeferredValue, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { DataTable, type Column } from "../../components/DataTable";
import { FilterBar } from "../../components/FilterBar";
import { FormField } from "../../components/FormField";
import { Select } from "../../components/Select";
import { StatusText } from "../../components/StatusText";
import { ViewState } from "../../components/ViewState";
import { useSelector } from "react-redux";
import { selectIsGuest, selectIsPlanner } from "../auth/authSlice";
import { useGetLocationsQuery, useGetSkusQuery } from "../catalog/catalogApi";
import { SplitShipmentDialog } from "../exceptions/ExceptionDialogs";
import { orderDetailPath } from "../orders/orderPaths";
import { useReleaseOrderMutation } from "../orders/ordersApi";
import { getAllowedOrderActions } from "../orders/orderSelectors";
import { useIdempotentKey } from "../../hooks/useIdempotentMutation";
import type { Priority } from "../../types/api";
import { parseApiError } from "../../utils/errors";
import { formatDateOnly, formatNumber } from "../../utils/format";
import { OutboundPagination, OutboundShipmentHistory } from "./OutboundShipmentHistory";
import {
  type CommonOutboundFilters,
  type DispatchReadiness,
  type OutboundOrder,
  type ShipmentProgress,
  useGetOutboundQuery,
} from "./outboundApi";
import styles from "./OutboundTab.module.css";

const READINESS: Record<DispatchReadiness, string> = {
  READY_FULL: "Fully Ready",
  READY_PARTIAL: "Partially Ready",
  WAITING_FOR_STOCK: "Awaiting Supply",
};

const PROGRESS: Record<ShipmentProgress, string> = {
  NOT_SHIPPED: "Not Shipped",
  PARTIALLY_SHIPPED: "Partially Shipped",
  SHIPPED: "Fully Shipped",
};

const filterOptions = <T extends string>(empty: string, options: Record<T, string>) => [
  { value: "", label: empty },
  ...Object.entries(options).map(([value, label]) => ({ value, label: String(label) })),
];

function warehousesLabel(order: OutboundOrder): string {
  const ready = new Set<string>();
  const planned = new Set<string>();
  for (const line of order.lines) {
    for (const warehouse of line.warehouses ?? []) {
      if (warehouse.ready_qty > 0) ready.add(warehouse.name + " (" + warehouse.code + ")");
    }
    if (line.remaining_qty > 0 && line.warehouse_code) {
      planned.add((line.warehouse_name ?? line.warehouse_code) + " (" + line.warehouse_code + ")");
    }
  }
  if (ready.size) return [...ready].join(", ");
  return planned.size ? [...planned].join(", ") + " (planned)" : "—";
}

export function OutboundTab() {
  const isGuest = useSelector(selectIsGuest);
  const isPlanner = useSelector(selectIsPlanner);
  const [search, setSearch] = useState("");
  const deferredSearch = useDeferredValue(search.trim());
  const [sku, setSku] = useState("");
  const [warehouse, setWarehouse] = useState("");
  const [priority, setPriority] = useState<Priority | "">("");
  const [readiness, setReadiness] = useState<DispatchReadiness | "">("");
  const [progress, setProgress] = useState<ShipmentProgress | "">("");
  const [page, setPage] = useState(1);
  const [shipment, setShipment] = useState<{ id: number; mode: "ship" | "split" } | null>(null);
  const [historyFor, setHistoryFor] = useState<Pick<OutboundOrder, "id" | "order_number"> | null>(
    null,
  );
  const historyHeading = useRef<HTMLHeadingElement>(null);
  const [announcement, setAnnouncement] = useState("");
  const [releaseError, setReleaseError] = useState("");
  const [release, { isLoading: releasing }] = useReleaseOrderMutation();
  const { getKey, renewKey } = useIdempotentKey();
  const { data: skus = [] } = useGetSkusQuery();
  const { data: locations = [] } = useGetLocationsQuery();
  const filters: CommonOutboundFilters = {
    q: deferredSearch || undefined,
    sku_id: sku ? Number(sku) : undefined,
    location_id: warehouse ? Number(warehouse) : undefined,
    priority: priority || undefined,
    progress: progress || undefined,
  };
  const queue = useGetOutboundQuery(
    { ...filters, readiness: readiness || undefined, page },
    {
      refetchOnMountOrArgChange: true,
    },
  );
  const summary = queue.currentData?.summary;

  async function releaseOrder(order: OutboundOrder) {
    setReleaseError("");
    setAnnouncement("");
    try {
      await release({ id: order.id, version: order.version, idempotencyKey: getKey() }).unwrap();
      renewKey();
      setAnnouncement(order.order_number + " released for fulfillment.");
    } catch (error) {
      const parsed = parseApiError(error);
      if (parsed.status === 409) {
        renewKey();
        queue.refetch();
      }
      setReleaseError(parsed.message);
    }
  }

  function showHistory(order: OutboundOrder) {
    setHistoryFor(order);
    historyHeading.current?.focus();
  }

  const columns: Column<OutboundOrder>[] = [
    {
      key: "order",
      header: "Order Number",
      render: (o) => <Link to={orderDetailPath(o.order_number)}>{o.order_number}</Link>,
    },
    { key: "customer", header: "Customer Name", render: (o) => o.customer_name },
    {
      key: "sku",
      header: "SKU Code and Product Name",
      render: (o) => (
        <ul className={styles.products}>
          {o.lines.map((line) => (
            <li key={line.id}>
              {line.sku_code} · {line.product_name}
            </li>
          ))}
        </ul>
      ),
    },
    { key: "warehouse", header: "Dispatch Warehouse", render: warehousesLabel },
    { key: "priority", header: "Order Priority", render: (o) => <StatusText value={o.priority} /> },
    {
      key: "ordered",
      header: "Ordered Quantity",
      align: "end",
      render: (o) => formatNumber(o.requested_qty),
    },
    {
      key: "shipped",
      header: "Already Shipped Quantity",
      align: "end",
      render: (o) => formatNumber(o.shipped_qty),
    },
    {
      key: "outstanding",
      header: "Outstanding Quantity",
      align: "end",
      render: (o) => formatNumber(o.remaining_qty),
    },
    {
      key: "ready",
      header: "Quantity Ready for Dispatch",
      align: "end",
      render: (o) => formatNumber(o.ready_qty),
    },
    {
      key: "awaiting",
      header: "Quantity Awaiting Supply",
      align: "end",
      render: (o) => formatNumber(Math.max(0, o.remaining_qty - o.ready_qty)),
    },
    {
      key: "promise",
      header: "Promised Ship Date",
      render: (o) => formatDateOnly(o.promised_ship_date),
    },
    {
      key: "status",
      header: "Dispatch Status",
      render: (o) => (
        <div className={styles.statuses}>
          {o.readiness && <span className={styles.pill}>{READINESS[o.readiness]}</span>}
          <span className={styles.pill}>{PROGRESS[o.progress]}</span>
        </div>
      ),
    },
    {
      key: "actions",
      header: "Actions",
      render: (o) => {
        const allowed = getAllowedOrderActions(o.status, isPlanner);
        return (
          <div className={styles.actions}>
            <Link to={orderDetailPath(o.order_number)}>View Order</Link>
            {allowed.includes("release") && (
              <button type="button" disabled={releasing} onClick={() => void releaseOrder(o)}>
                Release for Fulfillment
              </button>
            )}
            {o.ready_qty > 0 && allowed.includes("ship") && o.readiness === "READY_FULL" && (
              <button type="button" onClick={() => setShipment({ id: o.id, mode: "ship" })}>
                Full Shipment
              </button>
            )}
            {o.ready_qty > 0 && allowed.includes("split") && o.readiness === "READY_PARTIAL" && (
              <button type="button" onClick={() => setShipment({ id: o.id, mode: "split" })}>
                Partial Shipment
              </button>
            )}
            {o.shipped_qty > 0 && (
              <button type="button" onClick={() => showHistory(o)}>
                View Shipment History
              </button>
            )}
          </div>
        );
      },
    },
  ];

  return (
    <div className={styles.outbound}>
      <section aria-labelledby="outbound-orders-heading">
        <h2 id="outbound-orders-heading">Outbound orders</h2>
        <p className={styles.hint}>
          Ready quantities use allocated on-hand stock only. Shipment progress is tracked
          separately.
        </p>
        <FilterBar>
          <FormField id="outbound-search" label="Search orders, customers or SKUs">
            <input
              id="outbound-search"
              type="search"
              maxLength={128}
              value={search}
              onChange={(e) => {
                setSearch(e.target.value);
                setPage(1);
              }}
            />
          </FormField>
          <FormField id="outbound-sku" label="SKU">
            <Select
              id="outbound-sku"
              value={sku}
              onChange={(v) => {
                setSku(v);
                setPage(1);
              }}
              options={[
                { value: "", label: "All SKUs" },
                ...skus.map((s) => ({ value: String(s.id), label: s.sku_code + " · " + s.name })),
              ]}
            />
          </FormField>
          <FormField id="outbound-warehouse" label="Warehouse">
            <Select
              id="outbound-warehouse"
              value={warehouse}
              onChange={(v) => {
                setWarehouse(v);
                setPage(1);
              }}
              options={[
                { value: "", label: "All warehouses" },
                ...locations.map((l) => ({
                  value: String(l.id),
                  label: l.name + " (" + l.code + ")",
                })),
              ]}
            />
          </FormField>
          <FormField id="outbound-priority" label="Priority">
            <Select
              id="outbound-priority"
              value={priority}
              onChange={(v) => {
                setPriority(v as Priority | "");
                setPage(1);
              }}
              options={filterOptions("All priorities", { HIGH: "High", MED: "Medium", LOW: "Low" })}
            />
          </FormField>
          <FormField id="outbound-readiness" label="Dispatch readiness">
            <Select
              id="outbound-readiness"
              value={readiness}
              onChange={(v) => {
                setReadiness(v as DispatchReadiness | "");
                setPage(1);
              }}
              options={filterOptions("All readiness levels", READINESS)}
            />
          </FormField>
          <FormField id="outbound-progress" label="Shipment status">
            <Select
              id="outbound-progress"
              value={progress}
              onChange={(v) => {
                setProgress(v as ShipmentProgress | "");
                setPage(1);
              }}
              options={filterOptions("All shipment statuses", PROGRESS)}
            />
          </FormField>
        </FilterBar>
        {summary && (
          <div className={styles.cards} aria-label="Outbound overview">
            {[
              ["Fully Ready for Dispatch", summary.ready_full],
              ["Partially Ready for Dispatch", summary.ready_partial],
              ["Partially Shipped Orders", summary.partially_shipped],
              ["Fully Shipped Orders", summary.shipped],
              ["Total Units Ready for Dispatch", summary.total_ready_qty],
            ].map(([label, value]) => (
              <div className={styles.card} key={label}>
                <span>{label}</span>
                <strong>{formatNumber(Number(value))}</strong>
              </div>
            ))}
          </div>
        )}
        {announcement && <p role="status">{announcement}</p>}
        {releaseError && <p role="alert">{releaseError}</p>}
        {queue.isError ? (
          <ViewState
            state={{
              status: "error",
              message: parseApiError(queue.error).message,
              onRetry: queue.refetch,
            }}
          />
        ) : !queue.currentData ? (
          <ViewState state={{ status: "loading", label: "Loading outbound orders…" }} />
        ) : queue.currentData.orders.length ? (
          <DataTable
            caption="Outbound order queue"
            rows={queue.currentData.orders}
            columns={columns}
            getRowKey={(o) => o.id}
          />
        ) : (
          <ViewState
            state={{ status: "empty", title: "No outbound orders match these filters." }}
          />
        )}
        {queue.currentData &&
          (queue.currentData.total > queue.currentData.page_size || page > 1) && (
            <OutboundPagination
              label="Outbound orders pages"
              page={page}
              pageSize={queue.currentData.page_size}
              total={queue.currentData.total}
              onChange={setPage}
            />
          )}
      </section>
      <OutboundShipmentHistory
        filters={filters}
        order={historyFor}
        isGuest={isGuest}
        headingRef={historyHeading}
        clearOrder={() => setHistoryFor(null)}
      />
      {shipment && (
        <SplitShipmentDialog
          open
          orderId={shipment.id}
          mode={shipment.mode}
          onClose={() => setShipment(null)}
        />
      )}
    </div>
  );
}
