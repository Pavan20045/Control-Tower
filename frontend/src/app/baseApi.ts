import { createApi, fetchBaseQuery } from "@reduxjs/toolkit/query/react";
import { apiBaseUrl } from "./apiConfig";
import { setVerifiedRole } from "../features/auth/authSlice";
import { activeReviewerSession, markReviewerSession } from "../features/auth/reviewerSession";

const apiFetch = fetchBaseQuery({ baseUrl: apiBaseUrl });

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
