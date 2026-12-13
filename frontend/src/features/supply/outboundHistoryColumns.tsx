import { Link } from "react-router-dom";
import type { Column } from "../../components/DataTable";
import { formatDateTime, formatNumber } from "../../utils/format";
import { orderDetailPath } from "../orders/orderPaths";
import type { OutboundShipment } from "./outboundApi";

export const outboundHistoryColumns: Column<OutboundShipment>[] = [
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
