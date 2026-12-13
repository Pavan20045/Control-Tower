import { Link } from "react-router-dom";
import type { Location, Sku } from "../../types/api";
import { dateOfInstant, formatDateOnly } from "../../utils/format";
import type { PurchaseOrder } from "./procurementApi";
import { warehouseZone } from "./purchaseOrderLines";

interface Props {
  order: PurchaseOrder;
  skus: Sku[];
  locations: Location[];
}

export function PurchaseOrderDetails({ order, skus, locations }: Props) {
  return (
    <details>
      <summary>View PO lines</summary>
      <ul>
        {order.lines.map((line) => (
          <li key={line.id}>
            <strong>
              {skus.find((sku) => sku.id === line.sku_id)?.sku_code ?? `SKU #${line.sku_id}`}
            </strong>
            {" · "}
            {locations.find((location) => location.id === line.location_id)?.code ??
              `Warehouse #${line.location_id}`}
            {" · "}
            {line.received_qty} received · {line.ordered_qty} ordered
            {line.confirmed_qty != null && ` · ${line.confirmed_qty} confirmed`}
            {line.remaining_qty != null && ` · ${line.remaining_qty} remaining`}
            {" · ETA "}
            {formatDateOnly(
              dateOfInstant(line.expected_arrival_time, warehouseZone(locations, line.location_id)),
            )}
            {line.receipt_id !== null && (
              <>
                {" · "}
                <Link to={`/supply?tab=receipts&receipt_id=${line.receipt_id}`}>
                  View inbound receipt
                </Link>
              </>
            )}
          </li>
        ))}
      </ul>
      {order.cancellation_reason && <p>Cancellation reason: {order.cancellation_reason}</p>}
    </details>
  );
}
