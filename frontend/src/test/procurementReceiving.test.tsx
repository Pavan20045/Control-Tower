import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, it, vi } from "vitest";
import { ProcurementPage } from "../pages/ProcurementPage";
import { ReceiptsTab } from "../features/supply/ReceiptsTab";
import { renderWithProviders } from "./testUtils";

const supplier = { id: 1, name: "Fixture Supplier", code: "S", sku_links: [] };
const skus = [
  { id: 1, name: "First product", sku_code: "SKU-A" },
  { id: 2, name: "Second product", sku_code: "SKU-B" },
];
const locations = [
  { id: 1, name: "Mumbai", code: "BOM", timezone: "Asia/Kolkata" },
  { id: 2, name: "Berlin", code: "BER", timezone: "Europe/Berlin" },
];
const lines = [
  {
    id: 40,
    sku_id: 1,
    location_id: 1,
    ordered_qty: 8,
    received_qty: 0,
    expected_arrival_time: "2026-12-20T06:30:00Z",
    receipt_id: null,
  },
  {
    id: 41,
    sku_id: 2,
    location_id: 2,
    ordered_qty: 10,
    received_qty: 0,
    expected_arrival_time: "2026-12-21T11:00:00Z",
    receipt_id: null,
  },
];
const order = {
  id: 30,
  po_number: "PO-0030",
  supplier_id: 1,
  status: "APPROVED",
  version: 7,
  lines,
};
const receipt = {
  id: 50,
  receipt_code: "R-0050",
  sku_id: 1,
  location_id: 1,
  purchase_order_id: 30,
  quantity: 8,
  status: "IN_TRANSIT",
  version: 2,
  received_qty: 2,
  remaining_qty: 6,
  expected_arrival_time: "2026-12-20T06:30:00Z",
};

type Handler = (
  request: Request,
  path: string,
) => Response | Promise<Response | undefined> | undefined;
function mockApi(handle: Handler) {
  vi.stubGlobal(
    "fetch",
    vi.fn(async (request: Request) => {
      const path = new URL(request.url).pathname;
      const response = await handle(request, path);
      if (response) return response;
      if (path.endsWith("/skus")) return Response.json(skus);
      if (path.endsWith("/locations")) return Response.json(locations);
      if (path.endsWith("/suppliers")) return Response.json([supplier]);
      if (path.endsWith("/purchase-orders/next-number"))
        return Response.json({ po_number: "PO-0030" });
      if (path.endsWith("/purchase-orders")) return Response.json([order]);
      return Response.json([]);
    }),
  );
}

async function select(
  name: string,
  option: string,
  scope: Pick<typeof screen, "getByLabelText"> = screen,
) {
  const user = userEvent.setup();
  await user.click(scope.getByLabelText(name));
  await user.click(screen.getByRole("option", { name: option }));
}

afterEach(() => vi.unstubAllGlobals());

it("submits two distinct PO lines with their corresponding warehouse timezones", async () => {
  let payload: unknown;
  mockApi(async (request, path) => {
    if (path.endsWith("/purchase-orders") && request.method === "POST") {
      payload = await request.json();
      return Response.json(order);
    }
    return undefined;
  });
  renderWithProviders(<ProcurementPage />);
  fireEvent.click(screen.getByRole("button", { name: "+ New Purchase Order" }));
  await screen.findByDisplayValue("PO-0030");
  await select("Supplier", "Fixture Supplier (S)");
  fireEvent.click(screen.getByRole("button", { name: "Add Line" }));
  const first = within(screen.getByRole("group", { name: "Line 1" }));
  const second = within(screen.getByRole("group", { name: "Line 2" }));
  await select("SKU", "First product (SKU-A)", first);
  await select("Warehouse", "Mumbai (BOM)", first);
  await select("SKU", "Second product (SKU-B)", second);
  await select("Warehouse", "Berlin (BER)", second);
  fireEvent.change(first.getByLabelText(/Expected Arrival/), { target: { value: "2026-12-20" } });
  fireEvent.change(second.getByLabelText(/Expected Arrival/), { target: { value: "2026-12-21" } });
  fireEvent.click(screen.getByRole("button", { name: "Create Purchase Order" }));
  await waitFor(() =>
    expect(payload).toEqual({
      supplier_id: 1,
      lines: [
        {
          sku_id: 1,
          location_id: 1,
          ordered_qty: 10,
          expected_arrival_time: "2026-12-20T06:30:00.000Z",
        },
        {
          sku_id: 2,
          location_id: 2,
          ordered_qty: 10,
          expected_arrival_time: "2026-12-21T11:00:00.000Z",
        },
      ],
    }),
  );
});

it("confirms each line then confirms cancellation with a user-entered reason", async () => {
  let current: typeof order & { cancellation_reason?: string } = order;
  const bodies: unknown[] = [];
  mockApi(async (request, path) => {
    if (path.endsWith("/confirm")) {
      bodies.push(await request.json());
      current = { ...order, status: "PARTIALLY_RECEIVED", version: 8 };
      return Response.json(current);
    }
    if (path.endsWith("/cancel")) {
      bodies.push(await request.json());
      current = {
        ...current,
        status: "CANCELED",
        version: 9,
        cancellation_reason: "Supplier short",
      };
      return Response.json(current);
    }
    return path.endsWith("/purchase-orders") ? Response.json([current]) : undefined;
  });
  renderWithProviders(<ProcurementPage />);
  fireEvent.click(await screen.findByRole("button", { name: "Confirm Supplier" }));
  const quantities = screen.getAllByLabelText("Confirmed Quantity");
  fireEvent.change(quantities[0], { target: { value: "6" } });
  fireEvent.change(quantities[1], { target: { value: "9" } });
  fireEvent.change(screen.getByLabelText("Confirmation Reason"), {
    target: { value: "Supplier confirmed" },
  });
  fireEvent.click(screen.getByRole("button", { name: "Confirm & Generate Receipt" }));
  await screen.findByText("PARTIALLY_RECEIVED");
  await waitFor(() => expect(screen.getByRole("button", { name: "Cancel" })).toBeEnabled());
  fireEvent.click(screen.getByRole("button", { name: "Cancel" }));
  expect(screen.getByText(/Received stock is not reversed/)).toBeInTheDocument();
  fireEvent.change(screen.getByLabelText("Cancellation Reason"), {
    target: { value: "Supplier short" },
  });
  fireEvent.click(screen.getByRole("button", { name: "Confirm Cancellation" }));
  await waitFor(() =>
    expect(bodies).toEqual([
      {
        version: 7,
        reason: "Supplier confirmed",
        lines: [
          { line_id: 40, confirmed_qty: 6, expected_arrival_time: "2026-12-20T06:30:00.000Z" },
          { line_id: 41, confirmed_qty: 9, expected_arrival_time: "2026-12-21T11:00:00.000Z" },
        ],
      },
      { version: 8, reason: "Supplier short" },
    ]),
  );
  await screen.findByText("CANCELED");
  await userEvent.click(screen.getByText("View PO lines"));
  expect(screen.getByText("Cancellation reason: Supplier short")).toBeVisible();
});

it("receives part of a linked receipt, bounds quantity and refreshes its progress", async () => {
  let current = receipt;
  let payload: unknown;
  mockApi(async (request, path) => {
    if (path.endsWith("/receipts/50/receive")) {
      payload = await request.json();
      current = { ...receipt, version: 3, received_qty: 5, remaining_qty: 3 };
      return Response.json(current);
    }
    return path.endsWith("/receipts") ? Response.json([current]) : undefined;
  });
  renderWithProviders(<ReceiptsTab />, { route: "/supply?tab=receipts&receipt_id=50" });
  const receive = await screen.findByRole("button", { name: "Receive" });
  fireEvent.click(screen.getByRole("button", { name: "Edit" }));
  expect(screen.getByLabelText("Quantity")).toHaveAttribute("readonly");
  expect(screen.getByLabelText(/Expected Arrival/)).toBeEnabled();
  fireEvent.click(within(screen.getByRole("dialog")).getByRole("button", { name: "Cancel" }));
  expect(screen.getByRole("button", { name: "Cancel" })).toBeDisabled();
  fireEvent.click(receive);
  const quantity = screen.getByLabelText("Quantity to Receive");
  expect(quantity).toHaveValue("6");
  fireEvent.change(quantity, { target: { value: "7" } });
  fireEvent.click(screen.getByRole("button", { name: "Confirm Receive" }));
  expect(await screen.findByRole("alert")).toHaveTextContent(/1 to 6/);
  expect(payload).toBeUndefined();
  fireEvent.change(quantity, { target: { value: "3" } });
  fireEvent.click(screen.getByRole("button", { name: "Confirm Receive" }));
  expect(await screen.findByRole("cell", { name: "5" })).toBeInTheDocument();
  expect(payload).toEqual({ quantity: 3, version: 2 });
});

it("lets Support inspect PO progress and follow the exact inbound line without write controls", async () => {
  mockApi((_request, path) =>
    path.endsWith("/purchase-orders")
      ? Response.json([
          {
            ...order,
            status: "PARTIALLY_RECEIVED",
            lines: [
              { ...lines[0], receipt_id: 50, confirmed_qty: 6, received_qty: 2, remaining_qty: 4 },
            ],
          },
        ])
      : undefined,
  );
  renderWithProviders(<ProcurementPage />, { role: "support" });
  await userEvent.click(await screen.findByText("View PO lines"));
  expect(screen.getByText(/2 received/)).toHaveTextContent("6 confirmed");
  expect(screen.getByText(/2 received/)).toHaveTextContent("4 remaining");
  expect(screen.getByRole("link", { name: "View inbound receipt" })).toHaveAttribute(
    "href",
    "/supply?tab=receipts&receipt_id=50",
  );
  expect(
    screen.queryByRole("button", { name: /approve|confirm supplier|cancel|place order/i }),
  ).not.toBeInTheDocument();
});
