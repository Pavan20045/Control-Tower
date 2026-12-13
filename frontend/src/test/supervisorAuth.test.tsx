import { act, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { App } from "../App";
import { setVerifiedRole } from "../features/auth/authSlice";
import { startReviewerSession, restoreReviewerSession } from "../features/auth/reviewerSession";
import { renderWithProviders } from "./testUtils";

vi.mock("../features/supervisor/SupervisorDashboardPage", () => ({
  SupervisorDashboardPage: () => <p>Private supervisor metrics fixture</p>,
}));
vi.mock("../pages/OrdersListPage", () => ({
  OrdersListPage: () => <p>Public orders fixture</p>,
}));

describe("Supervisor role navigation and auth client", () => {
  beforeEach(() => vi.stubGlobal("localStorage", { getItem: vi.fn(() => null), setItem: vi.fn() }));
  afterEach(() => vi.unstubAllGlobals());

  it("restores a Supervisor using the existing server-verified cookie", async () => {
    const fetcher = vi.fn().mockImplementation(async () => Response.json({ role: "supervisor" }));
    vi.stubGlobal("fetch", fetcher);
    expect(await restoreReviewerSession()).toBe("supervisor");
    expect(await startReviewerSession("isolated-fixture-credential", "supervisor")).toBe(
      "supervisor",
    );
    expect(fetcher).toHaveBeenCalledTimes(3);
    expect(fetcher.mock.calls[0][1]).toMatchObject({ credentials: "include", cache: "no-store" });
    expect(fetcher.mock.calls[1][0]).toMatch(/reviewer-session\?role=supervisor$/);
    expect(fetcher.mock.calls[2][0]).toMatch(/\/me$/);
  });

  it.each(["planner", "support"] as const)(
    "does not render the Supervisor report for %s",
    async (role) => {
      renderWithProviders(<App />, { route: "/supervisor", role });
      expect(await screen.findByText(/limited to the Supervisor role/)).toBeInTheDocument();
      expect(screen.queryByText("Private supervisor metrics fixture")).not.toBeInTheDocument();
      expect(screen.queryByRole("link", { name: "Supervisor Dashboard" })).not.toBeInTheDocument();
    },
  );

  it("offers sign-in on the protected route without a mandatory startup gate", async () => {
    renderWithProviders(<App />, { route: "/supervisor", role: "guest" });
    expect(await screen.findByText(/Sign in with a Supervisor credential/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /^Orders$/ })).toBeInTheDocument();
    expect(screen.queryByText("Private supervisor metrics fixture")).not.toBeInTheDocument();
  });

  it("uses the dedicated dashboard as the Supervisor landing and navigation link", async () => {
    renderWithProviders(<App />, { route: "/", role: "supervisor" });
    await act(async () => {
      await vi.dynamicImportSettled();
    });
    expect(await screen.findByText("Private supervisor metrics fixture")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Supervisor Dashboard" })).toHaveAttribute(
      "href",
      "/supervisor",
    );
    expect(screen.getByRole("link", { name: "AI Planning Studio" })).toBeInTheDocument();
  });

  it("routes to Supervisor when the verified session arrives after the public landing", async () => {
    const { store } = renderWithProviders(<App />, { route: "/", role: "guest" });
    await act(async () => {
      await vi.dynamicImportSettled();
    });
    expect(await screen.findByText("Public orders fixture")).toBeInTheDocument();
    await act(async () => {
      store.dispatch(setVerifiedRole("supervisor"));
    });
    await act(async () => {
      await vi.dynamicImportSettled();
    });
    expect(await screen.findByText("Private supervisor metrics fixture")).toBeInTheDocument();
  });
});
