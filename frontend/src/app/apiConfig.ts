export function resolveApiBaseUrl(value: string | undefined): string {
  return value?.trim().replace(/\/+$/, "") || "/api/v1";
}

export const apiBaseUrl = resolveApiBaseUrl(import.meta.env.VITE_API_BASE_URL);
