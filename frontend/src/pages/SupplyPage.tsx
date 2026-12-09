import { useState } from "react";
import { InventoryTab } from "../features/supply/InventoryTab";
import { ReceiptsTab } from "../features/supply/ReceiptsTab";
import styles from "./SupplyPage.module.css";

type SupplyTab = "inventory" | "receipts";

export function SupplyPage() {
  const [tab, setTab] = useState<SupplyTab>("inventory");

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
      </div>
      {tab === "inventory" ? <InventoryTab /> : <ReceiptsTab />}
    </div>
  );
}
