import { useSelector } from "react-redux";
import { useSearchParams } from "react-router-dom";
import { selectIsGuest } from "../auth/authSlice";
import { useGetAuditLogsQuery } from "./auditApi";

export const AUDIT_PAGE_SIZE = 20;

export function useAuditLog() {
  const isGuest = useSelector(selectIsGuest);
  const [searchParams, setSearchParams] = useSearchParams();

  const entityType = searchParams.get("entity_type") ?? "";
  const action = searchParams.get("action") ?? "";
  const actor = searchParams.get("actor") ?? "";
  const role = searchParams.get("role") ?? "";
  const sort = searchParams.get("sort") ?? "newest";
  const page = Math.max(1, Number(searchParams.get("page") ?? "1") || 1);

  const auditQuery = useGetAuditLogsQuery(
    {
      entity_type: entityType || undefined,
      action: action || undefined,
      actor: actor || undefined,
      role: role || undefined,
      sort,
      page,
      page_size: AUDIT_PAGE_SIZE,
    },
    { skip: isGuest },
  );

  function updateParam(key: string, value: string) {
    const next = new URLSearchParams(searchParams);
    if (value) next.set(key, value);
    else next.delete(key);
    if (key !== "page") next.set("page", "1");
    setSearchParams(next);
  }

  return {
    isGuest,
    entityType,
    action,
    actor,
    role,
    sort,
    page,
    auditQuery,
    updateParam,
    clearFilters: () => setSearchParams(new URLSearchParams()),
  };
}
