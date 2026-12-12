import { screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { AppShell } from "../components/AppShell";
import { selectCanUseAi } from "../features/auth/authSlice";
import { renderWithProviders } from "./testUtils";

describe("public demo navigation", () => {
  afterEach(() => vi.unstubAllGlobals());
  it("shows sample pages and an optional sign-in, not private pages or role switching", () => {
    vi.stubGlobal("localStorage", { getItem: vi.fn(() => null), setItem: vi.fn() });
    renderWithProviders(<AppShell onReviewerSignIn={vi.fn()}>Demo orders</AppShell>, {
      role: "guest",
      route: "/orders",
    });
    expect(screen.getByText("Read-only demo")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Planner sign-in" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Orders" })).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Procurement" })).not.toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "AI Planning Studio" })).not.toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Audit Logs" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Role switcher" })).not.toBeInTheDocument();
  });

  it("allows AI in the public demo only for Planner", () => {
    expect(selectCanUseAi({ auth: { role: "guest", publicDemo: true } })).toBe(false);
    expect(selectCanUseAi({ auth: { role: "support", publicDemo: true } })).toBe(false);
    expect(selectCanUseAi({ auth: { role: "planner", publicDemo: true } })).toBe(true);
    expect(selectCanUseAi({ auth: { role: "support", publicDemo: false } })).toBe(true);
  });
});
