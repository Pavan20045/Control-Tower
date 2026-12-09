import type { FetchBaseQueryError } from "@reduxjs/toolkit/query";
import type { ApiErrorBody } from "../types/api";

export interface ParsedApiError {
  status: number;
  message: string;
  details: Record<string, unknown> | null;
}

export function parseApiError(err: unknown): ParsedApiError {
  if (typeof err === "object" && err !== null && "status" in err) {
    const fbErr = err as FetchBaseQueryError;
    const status = typeof fbErr.status === "number" ? fbErr.status : 500;
    const body = fbErr.data as ApiErrorBody | undefined;
    const msg = body?.error?.message;
    if (status === 409) {
      return {
        status,
        message: "This record changed — review the latest version.",
        details: body?.error?.details ?? null,
      };
    }
    if (status === 429 || status === 503) {
      return {
        status,
        message: msg ?? "Service temporarily busy or unavailable. Please retry.",
        details: body?.error?.details ?? null,
      };
    }
    return {
      status,
      message: msg ?? "Request failed. Please check your input and try again.",
      details: body?.error?.details ?? null,
    };
  }
  return { status: 500, message: "Unexpected error occurred.", details: null };
}
