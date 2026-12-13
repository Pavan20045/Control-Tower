import { fireEvent, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { ReviewerAccess } from "../features/auth/ReviewerAccess";
import { ProcurementPage } from "../pages/ProcurementPage";
import { AppShell } from "../components/AppShell";
import { selectCanUseAi } from "../features/auth/authSlice";
import { renderWithProviders } from "./testUtils";

describe("public demo navigation", () => {
  afterEach(() => vi.unstubAllGlobals());
  it("shows all modules and optional sign-in with a password-free read-only default", () => {
    vi.stubGlobal("localStorage", { getItem: vi.fn(() => null), setItem: vi.fn() });
    renderWithProviders(<AppShell onSelectRole={vi.fn()}>Demo orders</AppShell>, {
      role: "guest",
      route: "/orders",
    });
    const roleMenu = screen.getByRole("button", { name: "Read-only demo" });
    fireEvent.click(roleMenu);
    expect(screen.getByRole("button", { name: "Supervisor" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Orders" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Procurement" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "AI Planning Studio" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Audit Logs" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Sign Out" })).not.toBeInTheDocument();
  });

  it("keeps procurement tabs and actions visible, with a sign-in prompt before writes", () => {
    const signIn = vi.fn();
    const request = vi.fn().mockRejectedValue(new Error("No private fetch expected"));
    vi.stubGlobal("fetch", request);
    renderWithProviders(
      <ReviewerAccess.Provider value={signIn}>
        <ProcurementPage />
      </ReviewerAccess.Provider>,
      { role: "guest", route: "/procurement" },
    );
    expect(screen.getByRole("button", { name: "Purchase Orders" })).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Suppliers" }));
    expect(screen.getByText(/Sign in to view supplier records/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /Add Supplier/ }));
    expect(signIn).toHaveBeenCalledOnce();
    expect(
      request.mock.calls.some(([input]) =>
        /\/(suppliers|purchase-orders)(\?|$)/.test(
          input instanceof Request ? input.url : String(input),
        ),
      ),
    ).toBe(false);
  });

  it("preserves authenticated advisory AI for both roles", () => {
    expect(selectCanUseAi({ auth: { role: "guest" } })).toBe(false);
    expect(selectCanUseAi({ auth: { role: "support" } })).toBe(true);
    expect(selectCanUseAi({ auth: { role: "planner" } })).toBe(true);
    expect(selectCanUseAi({ auth: { role: "supervisor" } })).toBe(true);
  });
});
