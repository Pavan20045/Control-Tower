import { createApi, fetchBaseQuery } from "@reduxjs/toolkit/query/react";
import { apiBaseUrl } from "./apiConfig";
import { reviewerCredential } from "../features/auth/reviewerSession";
import type { Role } from "../types/api";

export const baseApi = createApi({
  reducerPath: "api",
  baseQuery: fetchBaseQuery({
    baseUrl: apiBaseUrl,
    prepareHeaders: (headers, { getState }) => {
      let token = reviewerCredential();
      if (import.meta.env.DEV) {
        const state = getState() as { auth: { role: Role } };
        token = state.auth.role === "planner" ? "planner-token" : "support-token";
      }
      if (token) headers.set("Authorization", `Bearer ${token}`);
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
