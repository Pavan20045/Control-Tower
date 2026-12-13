import type { Location } from "../../types/api";
import { fromDateTimeInput, resolveTimeZone, todayInTimeZone } from "../../utils/format";

export interface DraftPurchaseOrderLine {
  key: string;
  sku: string;
  warehouse: string;
  quantity: string;
  date: string;
}

export function emptyPurchaseOrderLine(): DraftPurchaseOrderLine {
  return { key: crypto.randomUUID(), sku: "", warehouse: "", quantity: "10", date: "" };
}

export function warehouseZone(locations: Location[], id: number) {
  return resolveTimeZone(locations.find((location) => location.id === id)?.timezone);
}

export function positiveQuantity(value: string): number {
  const quantity = Number(value);
  if (!value.trim() || !Number.isSafeInteger(quantity) || quantity < 1) {
    throw new Error("Quantity must be a positive whole number.");
  }
  return quantity;
}

export function purchaseArrival(value: string, zone: string) {
  return fromDateTimeInput((value || todayInTimeZone(zone)) + "T12:00", zone);
}

export function createPurchaseLine(line: DraftPurchaseOrderLine, locations: Location[]) {
  if (!line.sku || !line.warehouse) throw new Error("Select a SKU and warehouse for every line.");
  const location_id = Number(line.warehouse);
  return {
    sku_id: Number(line.sku),
    location_id,
    ordered_qty: positiveQuantity(line.quantity),
    expected_arrival_time: purchaseArrival(line.date, warehouseZone(locations, location_id)),
  };
}
