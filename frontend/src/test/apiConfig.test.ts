import { describe, expect, it } from "vitest";
import { resolveApiBaseUrl } from "../app/apiConfig";

describe("resolveApiBaseUrl", () => {
  it("retains the local relative API", () => {
    expect(resolveApiBaseUrl(undefined)).toBe("/api/v1");
    expect(resolveApiBaseUrl("   ")).toBe("/api/v1");
  });
  it("uses the deployed API base without a trailing separator", () => {
    expect(resolveApiBaseUrl(" https://api.example/api/v1/ ")).toBe("https://api.example/api/v1");
  });
});
