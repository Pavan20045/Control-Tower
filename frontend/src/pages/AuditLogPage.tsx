import { useState } from "react";
import { useSearchParams } from "react-router-dom";
import { useGetAuditLogsQuery } from "../features/audit/auditApi";
import { DataTable, type Column } from "../components/DataTable";
import { FilterBar } from "../components/FilterBar";
import { FormField } from "../components/FormField";
import { ViewState } from "../components/ViewState";
import type { AuditLogItem } from "../types/api";
import { parseApiError } from "../utils/errors";
import { formatDateTime } from "../utils/format";

export function AuditLogPage() {
  const [searchParams, setSearchParams] = useSearchParams();
  const [expandedId, setExpandedId] = useState<number | null>(null);

  const entityType = searchParams.get("entity_type") ?? "";
  const entityIdRaw = searchParams.get("entity_id") ?? "";
  const action = searchParams.get("action") ?? "";
  const page = Math.max(1, Number(searchParams.get("page") ?? "1") || 1);

  const entityIdNum = entityIdRaw ? Number(entityIdRaw) : undefined;
  const auditQuery = useGetAuditLogsQuery({
    entity_type: entityType || undefined,
    entity_id: Number.isFinite(entityIdNum) ? entityIdNum : undefined,
    action: action || undefined,
    page,
    page_size: 20,
  });

  function updateParam(key: string, value: string) {
    const next = new URLSearchParams(searchParams);
    if (value) next.set(key, value);
    else next.delete(key);
    if (key !== "page") next.set("page", "1");
    setSearchParams(next);
  }

  const columns: Column<AuditLogItem>[] = [
    { key: "created_at", header: "Time", render: (a) => formatDateTime(a.created_at) },
    { key: "actor", header: "Actor", render: (a) => `${a.actor} (${a.role})` },
    { key: "action", header: "Action", render: (a) => a.action },
    { key: "entity", header: "Entity", render: (a) => `${a.entity_type} #${a.entity_id}` },
    { key: "reason", header: "Reason", render: (a) => a.reason ?? "—" },
    {
      key: "details",
      header: "JSON",
      render: (a) => (
        <button
          type="button"
          onClick={() => setExpandedId(expandedId === a.id ? null : a.id)}
        >
          {expandedId === a.id ? "Hide" : "Show"}
        </button>
      ),
    },
  ];

  const rows = auditQuery.data ?? [];
  const expandedRow = rows.find((r) => r.id === expandedId) ?? null;

  const viewState = auditQuery.isLoading
    ? ({ status: "loading" } as const)
    : auditQuery.isError
      ? ({
          status: "error",
          message: parseApiError(auditQuery.error).message,
          onRetry: auditQuery.refetch,
        } as const)
      : rows.length === 0
        ? ({ status: "empty", title: "No audit logs found." } as const)
        : ({
            status: "ready",
            children: (
              <>
                <DataTable<AuditLogItem>
                  columns={columns}
                  rows={rows}
                  getRowKey={(r) => r.id}
                />
                {expandedRow && (
                  <div style={{ marginTop: "1rem", padding: "0.75rem", border: "1px solid var(--border-subtle, #ccc)" }}>
                    <h3>
                      Audit #{expandedRow.id} ({expandedRow.entity_type} #{expandedRow.entity_id})
                    </h3>
                    <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: "1rem" }}>
                      <div>
                        <strong>Before</strong>
                        <pre>{JSON.stringify(expandedRow.before_json, null, 2)}</pre>
                      </div>
                      <div>
                        <strong>After</strong>
                        <pre>{JSON.stringify(expandedRow.after_json, null, 2)}</pre>
                      </div>
                    </div>
                  </div>
                )}
              </>
            ),
          } as const);

  return (
    <section>
      <h1>Audit Log</h1>
      <FilterBar>
        <FormField label="Entity Type" id="audit-entity-type">
          <input
            id="audit-entity-type"
            value={entityType}
            onChange={(e) => updateParam("entity_type", e.target.value)}
            placeholder="e.g. order, receipt"
          />
        </FormField>
        <FormField label="Entity ID" id="audit-entity-id">
          <input
            id="audit-entity-id"
            type="number"
            value={entityIdRaw}
            onChange={(e) => updateParam("entity_id", e.target.value)}
          />
        </FormField>
        <FormField label="Action" id="audit-action">
          <input
            id="audit-action"
            value={action}
            onChange={(e) => updateParam("action", e.target.value)}
            placeholder="e.g. confirm, receive"
          />
        </FormField>
      </FilterBar>
      <ViewState state={viewState} />
      <div style={{ marginTop: "1rem", display: "flex", gap: "0.5rem" }}>
        <button
          type="button"
          disabled={page <= 1}
          onClick={() => updateParam("page", String(page - 1))}
        >
          Previous
        </button>
        <span>Page {page}</span>
        <button
          type="button"
          disabled={rows.length < 20}
          onClick={() => updateParam("page", String(page + 1))}
        >
          Next
        </button>
      </div>
    </section>
  );
}
