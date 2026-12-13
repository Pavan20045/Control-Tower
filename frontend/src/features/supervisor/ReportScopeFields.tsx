import type { ReactNode } from "react";
import { Select } from "../../components/Select";
import { FormField } from "../../components/FormField";
import type { LocationOption, ReportPeriod } from "./supervisorApi";
import styles from "./WarehouseIntelligenceReport.module.css";
import { ReportDateFields } from "./ReportDateFields";
const periods: { value: ReportPeriod; label: string }[] = [
  { value: "daily", label: "Daily (today)" },
  { value: "weekly", label: "Weekly (week to date)" },
  { value: "monthly", label: "Monthly (month to date)" },
  { value: "custom", label: "Custom date range" },
];

type Props = {
  locations: LocationOption[];
  period: ReportPeriod;
  warehouse?: number;
  from: string;
  to: string;
  setPeriod: (value: ReportPeriod) => void;
  setWarehouse: (value?: number) => void;
  setFrom: (value: string) => void;
  setTo: (value: string) => void;
  actions?: ReactNode;
};

export function ReportScopeFields({
  locations,
  period,
  warehouse,
  from,
  to,
  setPeriod,
  setWarehouse,
  setFrom,
  setTo,
  actions,
}: Props) {
  return (
    <div className={styles.filters}>
      <FormField id="report-warehouse" label="Report warehouse">
        <Select
          id="report-warehouse"
          value={String(warehouse ?? "")}
          onChange={(value) => setWarehouse(value ? Number(value) : undefined)}
          options={[
            { value: "", label: "All warehouses" },
            ...locations.map((location) => ({
              value: String(location.id),
              label: `${location.name} (${location.code})`,
            })),
          ]}
        />
      </FormField>
      <FormField id="report-period" label="Report period">
        <Select
          id="report-period"
          value={period}
          options={periods}
          onChange={(value) => setPeriod(value as ReportPeriod)}
        />
      </FormField>
      {period === "custom" && (
        <ReportDateFields from={from} to={to} setFrom={setFrom} setTo={setTo} />
      )}
      {actions}
    </div>
  );
}
