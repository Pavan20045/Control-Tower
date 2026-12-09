import { createApi, fetchBaseQuery } from "@reduxjs/toolkit/query/react";
import type { Role } from "../types/api";

export const baseApi = createApi({
  reducerPath: "api",
  baseQuery: fetchBaseQuery({
    baseUrl: "/api/v1",
    prepareHeaders: (headers, { getState }) => {
      const state = getState() as { auth: { role: Role } };
      const token = state.auth.role === "planner" ? "planner-token" : "support-token";
      headers.set("Authorization", `Bearer ${token}`);
      return headers;
    },
  }),
  tagTypes: [
    "orders",
    "order",
    "exceptions",
    "receipts",
    "inventory",
    "atp",
    "timeline",
    "audit",
    "skus",
    "locations",
  ],
  endpoints: () => ({}),
});
