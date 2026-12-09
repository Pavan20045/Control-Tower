import { baseApi } from "../../app/baseApi";
import type { AuditLogItem } from "../../types/api";

export interface AuditListParams {
  entity_type?: string;
  entity_id?: number;
  action?: string;
  actor?: string;
  role?: string;
  sort?: string;
  page?: number;
  page_size?: number;
}

export const auditApi = baseApi.injectEndpoints({
  endpoints: (builder) => ({
    getAuditLogs: builder.query<AuditLogItem[], AuditListParams | void>({
      query: (params) => {
        const sp = new URLSearchParams();
        if (params?.entity_type) sp.set("entity_type", params.entity_type);
        if (params?.entity_id !== undefined) sp.set("entity_id", String(params.entity_id));
        if (params?.action) sp.set("action", params.action);
        if (params?.actor) sp.set("actor", params.actor);
        if (params?.role) sp.set("role", params.role);
        if (params?.sort) sp.set("sort", params.sort);
        if (params?.page) sp.set("page", String(params.page));
        if (params?.page_size) sp.set("page_size", String(params.page_size));
        const qs = sp.toString();
        return `/audit-logs${qs ? `?${qs}` : ""}`;
      },
      providesTags: ["audit"],
    }),
  }),
});

export const { useGetAuditLogsQuery } = auditApi;
