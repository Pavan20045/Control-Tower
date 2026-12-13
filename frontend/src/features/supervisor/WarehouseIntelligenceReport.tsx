import { useState } from "react";
import { useSelector } from "react-redux";
import { selectIsSupervisor } from "../auth/authSlice";
import { useWarehouseReport } from "./useWarehouseReport";
import type { LocationOption } from "./supervisorApi";
import { REPORT_TITLE } from "./warehouseReportSections";
import styles from "./WarehouseIntelligenceReport.module.css";
import { WarehouseReportPanel } from "./WarehouseReportPanel";
export function WarehouseIntelligenceReport({
  locations,
  currentLocation,
}: {
  locations: LocationOption[];
  currentLocation?: number;
}) {
  const supervisor = useSelector(selectIsSupervisor);
  const [open, setOpen] = useState(false);

  const state = useWarehouseReport(locations);
  if (!supervisor) return null;
  return (
    <section className={styles.panel} aria-labelledby="warehouse-intelligence-heading">
      <div className={styles.header}>
        <div>
          <p className={styles.kicker}>SUPERVISOR BRIEFING · ADVISORY ONLY</p>
          <h2 id="warehouse-intelligence-heading">{REPORT_TITLE}</h2>
          <p>
            Review operational facts and suggested actions. Generating a report does not apply any
            changes.
          </p>
        </div>
        <button
          type="button"
          aria-expanded={open}
          aria-controls="warehouse-intelligence-panel"
          onClick={() => {
            if (!open && !state.report) state.fields.setWarehouse(currentLocation);
            setOpen(!open);
          }}
        >
          {open ? "Close report" : "Open Warehouse Intelligence Report"}
        </button>
      </div>
      {open && <WarehouseReportPanel locations={locations} state={state} />}
    </section>
  );
}
