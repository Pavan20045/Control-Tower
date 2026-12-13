import { useSearchParams } from "react-router-dom";
import type { Priority } from "../../types/api";
import { SEVERITIES } from "./chartUtils";
import { useGetSupervisorDashboardQuery } from "./supervisorApi";
const pageSize = 15;
export const priorities = ["HIGH", "MED", "LOW"] as const;

function positiveInt(value: string | null): number | undefined {
  const number = Number(value);
  return Number.isSafeInteger(number) && number > 0 ? number : undefined;
}
function updateFilters(
  search: URLSearchParams,
  changes: Record<string, string>,
  keepIssuePage: boolean,
) {
  const next = new URLSearchParams(search);
  if (!keepIssuePage) next.delete("issue_page");
  for (const [key, value] of Object.entries(changes)) {
    if (value) next.set(key, value);
    else next.delete(key);
  }
  return next;
}

export function useSupervisorDashboard() {
  const [search, setSearch] = useSearchParams();
  const locationId = positiveInt(search.get("location_id"));
  const skuId = positiveInt(search.get("sku_id"));
  const severity = SEVERITIES.find((item) => item === search.get("severity"));
  const priority: Priority | undefined = priorities.find((item) => item === search.get("priority"));
  const riskInput = search.get("min_risk") ?? "";
  const risk = riskInput === "" ? undefined : Number(riskInput);
  const from = search.get("date_from") ?? "";
  const to = search.get("date_to") ?? "";
  const page = positiveInt(search.get("issue_page")) ?? 1;
  const filterError =
    risk !== undefined && (!Number.isInteger(risk) || risk < 0 || risk > 100)
      ? "Minimum risk must be a whole number from 0 to 100."
      : from && to && from > to
        ? "The start date must be on or before the end date."
        : null;
  const query = useGetSupervisorDashboardQuery(
    {
      location_id: locationId,
      sku_id: skuId,
      severity,
      priority,
      min_risk: risk,
      date_from: from || undefined,
      date_to: to || undefined,
      issue_page: page,
      issue_page_size: pageSize,
    },
    { skip: !!filterError, refetchOnMountOrArgChange: true },
  );

  const update = (changes: Record<string, string>, keepIssuePage = false) =>
    setSearch(updateFilters(search, changes, keepIssuePage), { replace: true });

  const options = query.data?.filters;
  const data = query.currentData;
  const controls = { locationId, skuId, severity, priority, riskInput, from, to };
  return { query, options, data, update, filterError, search, setSearch, ...controls };
}
export type DashboardView = ReturnType<typeof useSupervisorDashboard>;
