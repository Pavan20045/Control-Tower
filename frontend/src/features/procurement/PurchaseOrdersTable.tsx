import { DataTable, type Column } from "../../components/DataTable";
import { StatusText } from "../../components/StatusText";
import type { Location, Sku } from "../../types/api";
import { dateOfInstant, formatDateOnly } from "../../utils/format";
import type { PurchaseOrder } from "./procurementApi";
import { PurchaseOrderActions, type PurchaseOrderAction } from "./PurchaseOrderActions";
import { PurchaseOrderDetails } from "./PurchaseOrderDetails";
import { warehouseZone } from "./purchaseOrderLines";

interface Props {
  rows: PurchaseOrder[];
  skus: Sku[];
  locations: Location[];
  canManage: boolean;
  disabled: boolean;
  onAction: (order: PurchaseOrder, action: PurchaseOrderAction) => void;
}

function orderEta(order: PurchaseOrder, locations: Location[]) {
  if (order.lines.length > 1) return "See line ETAs";
  const [line] = order.lines;
  if (!line) return "—";
  return formatDateOnly(
    dateOfInstant(line.expected_arrival_time, warehouseZone(locations, line.location_id)),
  );
}

export function PurchaseOrdersTable({
  rows,
  skus,
  locations,
  canManage,
  disabled,
  onAction,
}: Props) {
  const columns: Column<PurchaseOrder>[] = [
    { key: "number", header: "PO #", render: (order) => <strong>{order.po_number}</strong> },
    { key: "status", header: "Status", render: (order) => <StatusText value={order.status} /> },
    {
      key: "lines",
      header: "Lines",
      render: (order) => (
        <>
          {order.lines.length}
          <PurchaseOrderDetails order={order} skus={skus} locations={locations} />
        </>
      ),
    },
    { key: "eta", header: "ETA", render: (order) => orderEta(order, locations) },
  ];
  if (canManage) {
    columns.push({
      key: "actions",
      header: "Actions",
      align: "end",
      render: (order) => (
        <PurchaseOrderActions order={order} disabled={disabled} onAction={onAction} />
      ),
    });
  }
  return <DataTable rows={rows} columns={columns} getRowKey={(order) => order.id} />;
}
