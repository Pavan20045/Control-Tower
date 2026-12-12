import { describe, expect, it } from "vitest";
import { getAllowedOrderActions } from "../features/orders/orderSelectors";
import { parseApiError } from "../utils/errors";
import {
  dateOfInstant,
  formatDateOnly,
  formatDateTime,
  formatNumber,
  formatPlural,
  fromDateTimeInput,
  getTimezoneOptions,
  parseApiInstant,
  toDateTimeInput,
} from "../utils/format";

describe("format utils", () => {
  it("formats DATE strings without timezone shift", () => {
    expect(formatDateOnly("2026-10-12")).toBe("Oct 12, 2026");
    expect(formatDateOnly(null)).toBe("—");
  });

  it("renders legacy UTC and explicit offsets as the same IST instant across midnight", () => {
    expect(toDateTimeInput("2026-12-16T18:45:00")).toBe("2026-12-17T00:15");
    expect(toDateTimeInput("2026-12-17T00:15:00+05:30")).toBe("2026-12-17T00:15");
    expect(dateOfInstant("2026-12-16T18:45:00Z")).toBe("2026-12-17");
    expect(formatDateTime("2026-12-16T18:45:00Z")).toMatch(/Dec 17.*12:15.*AM IST/);
    expect(parseApiInstant("2026-12-16")).toBeNull();
    expect(formatDateOnly("2026-12-16")).toBe("Dec 16, 2026");
  });

  it("converts warehouse times exactly, including offset and DST handling", () => {
    expect(fromDateTimeInput("2026-12-17T00:15")).toBe("2026-12-16T18:45:00.000Z");
    expect(fromDateTimeInput("2026-12-17T09:00", "America/Los_Angeles")).toBe(
      "2026-12-17T17:00:00.000Z",
    );
    expect(toDateTimeInput("2026-12-17T17:00:00Z", "America/Los_Angeles")).toBe("2026-12-17T09:00");
    expect(() => fromDateTimeInput("2026-03-08T02:30", "America/Los_Angeles")).toThrow();
    expect(() => fromDateTimeInput("2026-11-01T01:30", "America/Los_Angeles")).toThrow();
    expect(() => fromDateTimeInput("2026-02-30T12:00")).toThrow();
  });

  it("offers canonical Asia/Kolkata without the historical alias, retaining other zones", () => {
    const values = getTimezoneOptions().map(({ value }) => value);
    expect(values.filter((zone) => zone === "Asia/Kolkata")).toHaveLength(1);
    expect(values).not.toContain("Asia/Calcutta");
    expect(values).toContain("America/Los_Angeles");
    expect(values).toContain("UTC");
  });

  it("formats numbers and plurals", () => {
    expect(formatNumber(1200)).toBe("1,200");
    expect(formatPlural(1, "order", "orders")).toBe("1 order");
    expect(formatPlural(3, "order", "orders")).toBe("3 orders");
  });
});

describe("parseApiError", () => {
  it("maps 409 to review latest version message", () => {
    const parsed = parseApiError({
      status: 409,
      data: { error: { code: "CONFLICT", message: "Stale", details: null, request_id: null } },
    });
    expect(parsed.status).toBe(409);
    expect(parsed.message).toBe("This record changed — review the latest version.");
  });

  it("preserves 422 server message", () => {
    const parsed = parseApiError({
      status: 422,
      data: {
        error: {
          code: "UNPROCESSABLE_ENTITY",
          message: "date_from cannot be after date_to",
          details: null,
          request_id: null,
        },
      },
    });
    expect(parsed.message).toBe("date_from cannot be after date_to");
  });
});

describe("getAllowedOrderActions", () => {
  it("maps order status to allowed buttons for planner", () => {
    expect(getAllowedOrderActions("DRAFT", true)).toEqual(["confirm", "edit", "cancel"]);
    expect(getAllowedOrderActions("CONFIRMED", true)).toEqual([
      "release",
      "split",
      "edit",
      "cancel",
    ]);
    expect(getAllowedOrderActions("SHIPPED", true)).toEqual([]);
  });

  it("hides all mutation controls for support role", () => {
    expect(getAllowedOrderActions("DRAFT", false)).toEqual([]);
    expect(getAllowedOrderActions("FULFILLING", false)).toEqual([]);
  });
});
