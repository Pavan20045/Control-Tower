import { useSearchParams } from "react-router-dom";
import { OutboundTab } from "../features/supply/OutboundTab";
import { InventoryTab } from "../features/supply/InventoryTab";
import { ReceiptsTab } from "../features/supply/ReceiptsTab";
import styles from "./SupplyPage.module.css";

type SupplyTab = "inventory" | "receipts" | "outbound";

export function SupplyPage() {
  const [searchParams, setSearchParams] = useSearchParams();
  const tabParam = searchParams.get("tab");
  const tab: SupplyTab =
    tabParam === "receipts" || tabParam === "outbound" ? tabParam : "inventory";
  const setTab = (next: SupplyTab) => {
    const sp = new URLSearchParams(searchParams);
    sp.set("tab", next);
    setSearchParams(sp);
  };

  return (
    <div>
      <h1 className={styles.title}>Supply Management</h1>
      <div className={styles.tabs} role="tablist" aria-label="Supply views">
        <button
          type="button"
          role="tab"
          aria-selected={tab === "inventory"}
          className={tab === "inventory" ? styles.activeTab : styles.tab}
          onClick={() => setTab("inventory")}
        >
          On-Hand Inventory
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={tab === "receipts"}
          className={tab === "receipts" ? styles.activeTab : styles.tab}
          onClick={() => setTab("receipts")}
        >
          Inbound Receipts
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={tab === "outbound"}
          aria-controls={tab === "outbound" ? "outbound-panel" : undefined}
          id="outbound-tab"
          className={tab === "outbound" ? styles.activeTab : styles.tab}
          onClick={() => setTab("outbound")}
        >
          Outbound
        </button>
      </div>
      {tab === "inventory" && <InventoryTab />}
      {tab === "receipts" && <ReceiptsTab />}
      {tab === "outbound" && (
        <div id="outbound-panel" role="tabpanel" aria-labelledby="outbound-tab">
          <OutboundTab />
        </div>
      )}
    </div>
  );
}
