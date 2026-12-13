import { act, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { App } from "../App";
import {
  markReviewerSession,
  startReviewerSession,
  restoreReviewerSession,
} from "../features/auth/reviewerSession";
import { renderWithProviders } from "./testUtils";

vi.mock("../features/supervisor/SupervisorDashboardPage", () => ({
  SupervisorDashboardPage: () => <p>Private supervisor metrics fixture</p>,
}));
vi.mock("../pages/OrdersListPage", () => ({
  OrdersListPage: () => <p>Public orders fixture</p>,
}));

describe("Supervisor role navigation and auth client", () => {
  beforeEach(() => vi.stubGlobal("localStorage", { getItem: vi.fn(() => null), setItem: vi.fn() }));
  afterEach(() => {
    markReviewerSession(false);
    vi.unstubAllGlobals();
  });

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
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => Response.json({ role: "guest" })),
    );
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

  it("waits for backend verification before choosing the Supervisor landing", async () => {
    let finishRestore!: (response: Response) => void;
    vi.stubGlobal(
      "fetch",
      vi.fn(
        () =>
          new Promise<Response>((resolve) => {
            finishRestore = resolve;
          }),
      ),
    );
    renderWithProviders(<App />, { route: "/", role: "guest" });
    expect(screen.getByRole("status")).toHaveTextContent("Checking your session");
    expect(screen.queryByText("Public orders fixture")).not.toBeInTheDocument();
    await act(async () => {
      finishRestore(Response.json({ role: "supervisor" }));
      await vi.dynamicImportSettled();
    });
    expect(await screen.findByText("Private supervisor metrics fixture")).toBeInTheDocument();
    expect(screen.queryByText("Public orders fixture")).not.toBeInTheDocument();
  });
});
