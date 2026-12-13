import { useRef, useState } from "react";
import type { LocationOption, ReportPeriod, ReportScope, WarehouseReport } from "./supervisorApi";
import { useGenerateWarehouseReportMutation } from "./supervisorApi";

interface ReportState {
  data: WarehouseReport;
  scope: ReportScope;
  location?: LocationOption;
}
interface RetryKey {
  fingerprint: string;
  key: string;
}

function getKey(retry: RetryKey | undefined, scope: ReportScope): RetryKey {
  const fingerprint = JSON.stringify(scope);
  return { fingerprint, key: retry?.fingerprint === fingerprint ? retry.key : crypto.randomUUID() };
}

function sameScope(previous: ReportScope, next: ReportScope) {
  return (
    previous.period === next.period &&
    previous.location_id === next.location_id &&
    previous.date_from === next.date_from &&
    previous.date_to === next.date_to
  );
}

export function useWarehouseReport(locations: LocationOption[]) {
  const [period, setPeriod] = useState<ReportPeriod>("daily");
  const [warehouse, setWarehouse] = useState<number>();
  const [from, setFrom] = useState("");
  const [to, setTo] = useState("");
  const [notice, setNotice] = useState("");
  const [report, setReport] = useState<ReportState>();
  const [generate, result] = useGenerateWarehouseReportMutation();
  const retry = useRef<RetryKey>();
  const complete = period !== "custom" || Boolean(from && to && from <= to);
  const scope: ReportScope = {
    period,
    location_id: warehouse,
    ...(period === "custom" ? { date_from: from, date_to: to } : {}),
  };

  async function run() {
    if (!complete || result.isLoading) return;
    setNotice("");
    retry.current = getKey(retry.current, scope);
    try {
      const data = await generate({ ...scope, idempotencyKey: retry.current.key }).unwrap();
      setReport({ data, scope, location: locations.find(({ id }) => id === warehouse) });
      retry.current = undefined;
    } catch {
      // Keep the request key on failure so retries cannot duplicate work.
    }
  }
  const criteriaChanged = report && !sameScope(report.scope, scope);
  const fields = { period, warehouse, from, to, setPeriod, setWarehouse, setFrom, setTo };
  return { fields, notice, setNotice, report, result, complete, run, criteriaChanged };
}

export type WarehouseReportState = ReturnType<typeof useWarehouseReport>;
