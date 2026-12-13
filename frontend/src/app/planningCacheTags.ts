// Allocation is recomputed per SKU, so a mutation can change the plans of orders
// other than its target. Use the general "order" tag for those operations.
export const demandPlanningTags = [
  "orders",
  "order",
  "exceptions",
  "atp",
  "timeline",
  "audit",
] as const;
export const inventoryPlanningTags = [...demandPlanningTags, "inventory"] as const;
export const receiptPlanningTags = [...demandPlanningTags, "receipts"] as const;
export const supplyPlanningTags = [...receiptPlanningTags, "inventory"] as const;
