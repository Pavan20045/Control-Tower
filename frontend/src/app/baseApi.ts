import { createApi, fetchBaseQuery } from "@reduxjs/toolkit/query/react";
import { apiBaseUrl } from "./apiConfig";
import { setVerifiedRole } from "../features/auth/authSlice";
import { activeReviewerSession, markReviewerSession } from "../features/auth/reviewerSession";
import type { Role } from "../types/api";

const apiFetch = fetchBaseQuery({
  baseUrl: apiBaseUrl,
  prepareHeaders: (headers, { getState }) => {
    if (import.meta.env.DEV) {
      const state = getState() as { auth: { role: Role } };
      if (state.auth.role === "supervisor") return headers;
      const token = state.auth.role === "planner" ? "planner-token" : "support-token";
      headers.set("Authorization", `Bearer ${token}`);
    }
    return headers;
  },
});

const sessionQuery: typeof apiFetch = async (args, api, options) => {
  const session = activeReviewerSession();
  const request = typeof args === "string" ? { url: args } : args;
  const result = await apiFetch(
    { ...request, credentials: session === null ? "omit" : "include" },
    api,
    options,
  );
  if (session !== null && session === activeReviewerSession() && result.error?.status === 401) {
    markReviewerSession(false);
    api.dispatch(setVerifiedRole("guest"));
    api.dispatch(baseApi.util.resetApiState());
  }
  return result;
};

export const baseApi = createApi({
  reducerPath: "api",
  baseQuery: sessionQuery,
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
