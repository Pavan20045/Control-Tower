import { describe, expect, it } from "vitest";
import { getAllowedOrderActions } from "../features/orders/orderSelectors";
import { parseApiError } from "../utils/errors";
import { formatDateOnly, formatNumber, formatPlural } from "../utils/format";

describe("format utils", () => {
  it("formats DATE strings without timezone shift", () => {
    expect(formatDateOnly("2026-10-12")).toBe("Oct 12, 2026");
    expect(formatDateOnly(null)).toBe("—");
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
