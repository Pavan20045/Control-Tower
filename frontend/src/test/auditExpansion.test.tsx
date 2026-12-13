import { expect, it, vi } from "vitest";
import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { AuditLogPage } from "../pages/AuditLogPage";
import { renderWithProviders } from "./testUtils";

const shipment = {
  sku_code: "SKU-A",
  product_name: "Fixture product",
  warehouse_code: "BOM",
  warehouse_name: "Mumbai",
  shipped_qty: 2,
  previous_shipped_qty: 1,
  new_shipped_qty: 3,
  remaining_qty: 4,
};

it("expands an audit event, shows dispatch facts and toggles unchanged fields", async () => {
  const event = {
    id: 4,
    actor: "planner",
    role: "planner",
    action: "ACTION_SPLIT_SHIPMENT",
    activity_label: "Partial Shipment Recorded",
    entity_type: "order",
    entity_id: 5,
    entity_label: "Order O-4",
    related_link: "/orders/O-4",
    created_at: "2026-12-13T13:00:00Z",
    before_json: { status: "CONFIRMED", owner: "Fixture owner" },
    after_json: { status: "PARTIALLY_SHIPPED", owner: "Fixture owner", shipment_lines: [shipment] },
  };
  vi.stubGlobal(
    "fetch",
    vi.fn(async () => Response.json([event])),
  );
  try {
    const user = userEvent.setup();
    renderWithProviders(<AuditLogPage />, { role: "planner", route: "/audit" });
    await user.click(await screen.findByRole("button", { name: "View Details" }));
    expect(screen.getByRole("link", { name: /View Order O-4/ })).toHaveAttribute(
      "href",
      "/orders/O-4",
    );
    expect(
      within(screen.getByRole("table", { name: "Shipment quantities" })).getByText(
        "Fixture product (SKU-A)",
      ),
    ).toBeInTheDocument();
    expect(screen.queryByRole("cell", { name: "owner" })).not.toBeInTheDocument();
    await user.click(screen.getByRole("checkbox", { name: "Show Unchanged Fields" }));
    expect(screen.getByRole("cell", { name: "owner" })).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Hide Details" }));
    expect(screen.queryByRole("table", { name: "Shipment quantities" })).not.toBeInTheDocument();
  } finally {
    vi.unstubAllGlobals();
  }
});
