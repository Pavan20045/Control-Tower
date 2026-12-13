import { createApi, fetchBaseQuery } from "@reduxjs/toolkit/query/react";
import { apiBaseUrl } from "./apiConfig";
import type { Role } from "../types/api";
import {
  activeReviewerSession,
  recheckReviewerSession,
  reviewerEpoch,
} from "../features/auth/reviewerSession";
import { syncReviewerRole } from "../features/auth/reviewerSynchronization";

const apiFetch = fetchBaseQuery({ baseUrl: apiBaseUrl });

const sessionQuery: typeof apiFetch = async (args, api, options) => {
  const epoch = reviewerEpoch();
  const session = activeReviewerSession();
  const request = typeof args === "string" ? { url: args } : args;
  const result = await apiFetch(
    { ...request, credentials: session === null ? "omit" : "include" },
    api,
    options,
  );
  if (session !== null && epoch === reviewerEpoch() && result.error?.status === 401) {
    const verified = await recheckReviewerSession(epoch);
    const { auth } = api.getState() as { auth: { role: Role } };
    syncReviewerRole(verified, auth.role, epoch, api.dispatch);
  }
  if (epoch !== reviewerEpoch()) {
    return { error: { status: "CUSTOM_ERROR", error: "The reviewer session changed." } };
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
