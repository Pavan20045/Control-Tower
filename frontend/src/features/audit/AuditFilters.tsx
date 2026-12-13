import { AuditSelectFilter } from "./AuditSelectFilter";
import { FilterBar } from "../../components/FilterBar";
import { FormField } from "../../components/FormField";
const ENTITY_OPTIONS = [
  { value: "", label: "All Entities" },
  { value: "order", label: "Order" },
  { value: "receipt", label: "Receipt" },
  { value: "sku", label: "SKU" },
  { value: "location", label: "Location" },
  { value: "order_line", label: "Order Line" },
  { value: "purchase_order", label: "Purchase Order" },
  { value: "ai_proposal", label: "AI Proposal" },
];

const ACTION_OPTIONS = [
  { value: "", label: "All Activities" },
  { value: "ORDER_CREATE", label: "Order Created" },
  { value: "ORDER_CONFIRM", label: "Order Confirmed" },
  { value: "ORDER_RELEASE", label: "Order Released" },
  { value: "ORDER_SHIP", label: "Order Shipped" },
  { value: "ORDER_CANCEL", label: "Order Canceled" },
  { value: "INVENTORY_ADJUST", label: "Inventory Adjusted" },
  { value: "RECEIPT_CREATE", label: "Receipt Created" },
  { value: "RECEIPT_UPDATE", label: "Receipt Updated" },
  { value: "RECEIPT_RECEIVE", label: "Receipt Received" },
  { value: "RECEIPT_CANCEL", label: "Receipt Canceled" },
  { value: "ACTION_EXPEDITE_RECEIPT", label: "Receipt Expedited" },
  { value: "ACTION_REASSIGN_LOCATION", label: "Fulfillment Location Reassigned" },
  { value: "ACTION_OVERRIDE_PROMISED_DATE", label: "Promised Date Overridden" },
  { value: "ACTION_SPLIT_SHIPMENT", label: "Partial Shipment Recorded" },
  { value: "AI_PROPOSAL_CONFIRM", label: "AI Proposal Approved" },
  { value: "LOCATION_CREATE", label: "Location Created" },
  { value: "LOCATION_UPDATE", label: "Location Updated" },
  { value: "ORDER_COMMUNICATION_SAVE", label: "Order Communication Saved" },
  { value: "ORDER_LINE_ADD", label: "Order Line Added" },
  { value: "ORDER_LINE_DELETE", label: "Order Line Deleted" },
  { value: "ORDER_LINE_UPDATE", label: "Order Line Updated" },
  { value: "ORDER_STATUS_CHANGE", label: "Order Status Changed" },
  { value: "ORDER_UPDATE", label: "Order Updated" },
  { value: "PO_CREATE", label: "Purchase Order Created" },
  { value: "PO_STATUS_CHANGE", label: "Purchase Order Status Changed" },
  { value: "PO_RECEIVE", label: "Purchase Order Receipt Recorded" },
  { value: "PO_RECEIPT_ETA", label: "Purchase Order Receipt ETA Updated" },
  { value: "PO_RECEIPT_RECONCILE", label: "Purchase Order Receipt Reconciled" },
  { value: "RECEIPT_IN_TRANSIT", label: "Receipt Marked In Transit" },
  { value: "SKU_CREATE", label: "SKU Created" },
  { value: "SKU_UPDATE", label: "SKU Updated" },
  { value: "SUPPLIER_CREATE", label: "Supplier Created" },
  { value: "SUPPLIER_UPDATE", label: "Supplier Updated" },
];
import styles from "../../pages/AuditLogPage.module.css";

const ROLE_OPTIONS = [
  { value: "", label: "All" },
  ...["planner", "support", "supervisor"].map((role) => ({ value: role, label: role })),
];
const SORT_OPTIONS = [
  { value: "newest", label: "Newest first" },
  { value: "oldest", label: "Oldest first" },
];

interface Props {
  entityType: string;
  action: string;
  actor: string;
  role: string;
  sort: string;
  updateParam: (key: string, value: string) => void;
  clearFilters: () => void;
}
export function AuditFilters({
  entityType,
  action,
  actor,
  role,
  sort,
  updateParam,
  clearFilters,
}: Props) {
  return (
    <div className={styles.filterCard}>
      <FilterBar>
        <AuditSelectFilter
          label="Entity Type"
          id="audit-entity-type"
          value={entityType}
          options={ENTITY_OPTIONS}
          onChange={(value) => updateParam("entity_type", value)}
        />
        <AuditSelectFilter
          label="Activity Type"
          id="audit-action"
          value={action}
          options={ACTION_OPTIONS}
          onChange={(value) => updateParam("action", value)}
        />
        <FormField label="Performed By" id="audit-actor">
          <input
            id="audit-actor"
            value={actor}
            onChange={(e) => updateParam("actor", e.target.value)}
            placeholder="e.g. planner, seed"
          />
        </FormField>
        <AuditSelectFilter
          label="Role"
          id="audit-role"
          value={role}
          options={ROLE_OPTIONS}
          onChange={(value) => updateParam("role", value)}
        />
        <AuditSelectFilter
          label="Sort"
          id="audit-sort"
          value={sort}
          options={SORT_OPTIONS}
          onChange={(value) => updateParam("sort", value)}
        />
        <div className={styles.filterActions}>
          <button type="button" className={styles.clearBtn} onClick={clearFilters}>
            Clear Filters
          </button>
        </div>
      </FilterBar>
    </div>
  );
}
