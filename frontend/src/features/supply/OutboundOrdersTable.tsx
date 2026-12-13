import { Link } from "react-router-dom";
import { DataTable, type Column } from "../../components/DataTable";
import { StatusText } from "../../components/StatusText";
import { formatDateOnly, formatNumber } from "../../utils/format";
import { orderDetailPath } from "../orders/orderPaths";
import type { OutboundOrder } from "./outboundApi";
import { READINESS, PROGRESS } from "./outboundLabels";
import { OutboundOrderActions, type OutboundActions } from "./OutboundOrderActions";
import styles from "./OutboundTab.module.css";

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

export function OutboundOrdersTable({
  orders,
  actions,
}: {
  orders: OutboundOrder[];
  actions: OutboundActions;
}) {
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
      render: (order) => <OutboundOrderActions order={order} actions={actions} />,
    },
  ];

  return (
    <DataTable
      caption="Outbound order queue"
      rows={orders}
      columns={columns}
      getRowKey={(order) => order.id}
    />
  );
}
