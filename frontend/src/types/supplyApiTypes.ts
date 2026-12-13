export type ReceiptStatus = "PLANNED" | "IN_TRANSIT" | "RECEIVED" | "CANCELED";

export interface InventoryBalance {
  id: number;
  sku_id: number;
  location_id: number;
  on_hand_qty: number;
  version: number;
  updated_at: string;
}

export interface Receipt {
  id: number;
  receipt_code: string;
  sku_id: number;
  location_id: number;
  quantity: number;
  received_qty?: number;
  remaining_qty?: number;
  purchase_order_id?: number | null;
  expected_arrival_time: string;
  original_expected_arrival_time: string;
  status: ReceiptStatus;
  received_at: string | null;
  canceled_at: string | null;
  version: number;
  created_at: string;
  updated_at: string;
}
