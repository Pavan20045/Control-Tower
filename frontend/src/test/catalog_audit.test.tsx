import { CatalogExceptions } from "../features/catalog/CatalogExceptions";
import { describe, expect, it, vi } from "vitest";
import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { SkusPage } from "../pages/SkusPage";
import { LocationsPage } from "../pages/LocationsPage";
import { AuditLogPage } from "../pages/AuditLogPage";
import { renderWithProviders } from "./testUtils";

describe("SkusPage and LocationsPage", () => {
  it("validates empty SKU form and shows duplicate 409 message", async () => {
    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const method = input instanceof Request ? input.method : init?.method;
      if (method === "POST") {
        return new Response(JSON.stringify({ detail: "Duplicate sku_code" }), { status: 409 });
      }
      return new Response("[]", { status: 200 });
    });
    vi.stubGlobal("fetch", fetchMock);
    const user = userEvent.setup();
    renderWithProviders(<SkusPage />, { role: "planner" });

    await user.click(screen.getByRole("button", { name: /\+ Add SKU/i }));
    await user.click(screen.getByRole("button", { name: /Create SKU/i }));
    expect(screen.getByText(/SKU code is required/i)).toBeInTheDocument();

    await user.type(screen.getByLabelText(/SKU Code/i), "DUP-1");
    await user.type(screen.getByLabelText(/^Name$/i), "Duplicate");
    await user.click(screen.getByRole("button", { name: /Create SKU/i }));

    await waitFor(() =>
      expect(screen.getByText(/A SKU with this code already exists/i)).toBeInTheDocument(),
    );
    vi.unstubAllGlobals();
  });

  it("shows duplicate 409 message on LocationsPage", async () => {
    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const method = input instanceof Request ? input.method : init?.method;
      if (method === "POST") {
        return new Response(JSON.stringify({ detail: "Duplicate code" }), { status: 409 });
      }
      return new Response("[]", { status: 200 });
    });
    vi.stubGlobal("fetch", fetchMock);
    const user = userEvent.setup();
    renderWithProviders(<LocationsPage />, { role: "planner" });

    await user.click(screen.getByRole("button", { name: /\+ Add Location/i }));
    await user.type(screen.getByLabelText(/^Code$/i), "NJ");
    await user.type(screen.getByLabelText(/^Name$/i), "New Jersey");
    await user.click(screen.getByRole("button", { name: /Create Location/i }));

    await waitFor(() =>
      expect(screen.getByText(/A location with this code already exists/i)).toBeInTheDocument(),
    );
    vi.unstubAllGlobals();
  });
});

describe("AuditLogPage", () => {
  it("builds query params from filter inputs", async () => {
    const fetchMock = vi.fn<(input: RequestInfo | URL) => Promise<Response>>(
      async () => new Response("[]", { status: 200 }),
    );
    vi.stubGlobal("fetch", fetchMock);
    const user = userEvent.setup();
    renderWithProviders(<AuditLogPage />, { role: "planner" });

    await waitFor(() => expect(fetchMock).toHaveBeenCalled());
    await user.selectOptions(screen.getByLabelText(/Entity Type/i), "order");
    await waitFor(() =>
      expect(
        fetchMock.mock.calls.some((c) =>
          (c[0] instanceof Request ? c[0].url : String(c[0])).includes("entity_type=order"),
        ),
      ).toBe(true),
    );
    await user.selectOptions(screen.getByLabelText(/Activity Type/i), "ORDER_LINE_UPDATE");
    await waitFor(() =>
      expect(
        fetchMock.mock.calls.some(([input]) => {
          const params = new URL(input instanceof Request ? input.url : String(input)).searchParams;
          return (
            params.get("entity_type") === "order" && params.get("action") === "ORDER_LINE_UPDATE"
          );
        }),
      ).toBe(true),
    );
    vi.unstubAllGlobals();
  });
});

describe("SkusPage UOM field", () => {
  it("submits the optional Unit of Measure using the backend SKU field", async () => {
    const submitted = vi.fn();
    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: RequestInfo | URL) => {
        if (input instanceof Request && input.method === "POST") {
          submitted(await input.json());
          return Response.json({ id: 17 }, { status: 201 });
        }
        return Response.json([]);
      }),
    );
    try {
      const user = userEvent.setup();
      renderWithProviders(<SkusPage />);
      await user.click(screen.getByRole("button", { name: /\+ Add SKU/i }));
      await user.type(screen.getByLabelText(/SKU Code/i), "SKU-UOM");
      await user.type(screen.getByLabelText(/^Name$/i), "Carton stock");
      const uomInput = screen.getByLabelText(/Unit of Measure/i);
      await user.type(uomInput, "box");
      expect(uomInput).toHaveValue("box");
      await user.click(screen.getByRole("button", { name: /Create SKU/i }));
      await waitFor(() =>
        expect(submitted).toHaveBeenCalledWith({
          sku_code: "SKU-UOM",
          name: "Carton stock",
          unit_of_measure: "box",
          lead_time_days: 0,
        }),
      );
    } finally {
      vi.unstubAllGlobals();
    }
  });
});

describe("catalog exception panel", () => {
  it("fetches each warehouse page from the server and links using the business order number", async () => {
    const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
      const query = new URL(input instanceof Request ? input.url : String(input)).searchParams;
      expect(query.get("location_id")).toBe("9");
      const page = query.get("page");
      return Response.json([
        {
          id: Number(page),
          order_id: Number(page),
          order_number: `ORD-${page}`,
          type: "BACKORDER",
          severity: "HIGH",
          message: `Warehouse exception ${page}`,
        },
      ]);
    });
    vi.stubGlobal("fetch", fetchMock);
    const user = userEvent.setup();
    renderWithProviders(
      <CatalogExceptions scope={{ location_id: 9 }} count={21} emptyTitle="No exceptions." />,
    );
    expect(await screen.findByRole("link", { name: "ORD-1" })).toHaveAttribute(
      "href",
      "/orders/ORD-1",
    );
    await user.click(screen.getByRole("button", { name: "Next" }));
    expect(await screen.findByRole("link", { name: "ORD-2" })).toBeVisible();
    expect(screen.getByRole("button", { name: "Next" })).toBeDisabled();
    vi.unstubAllGlobals();
  });
});
