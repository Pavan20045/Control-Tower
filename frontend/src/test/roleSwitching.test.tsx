import { fireEvent, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { ReviewerProfile } from "../components/ReviewerProfile";
import { selectRole } from "../features/auth/authSlice";
import { ReviewerGate } from "../features/auth/ReviewerGate";
import { markReviewerSession } from "../features/auth/reviewerSession";
import { useSelector } from "react-redux";
import { renderWithProviders } from "./testUtils";

function ProfileHarness({ onChange }: { onChange: () => void }) {
  const role = useSelector(selectRole);
  return (
    <ReviewerGate onRoleChange={onChange}>
      {(signOut, choose) => (
        <ReviewerProfile role={role} onReviewerSignOut={signOut} onSelectRole={choose} />
      )}
    </ReviewerGate>
  );
}

describe("reviewer role switch", () => {
  afterEach(() => {
    markReviewerSession(false);
    vi.unstubAllGlobals();
  });

  it("keeps the active role after cancellation or failed authentication", async () => {
    const fetcher = vi
      .fn()
      .mockImplementation(async (url: string) =>
        url.includes("reviewer-session")
          ? new Response(null, { status: 401 })
          : Response.json({ role: "planner" }),
      );
    vi.stubGlobal("fetch", fetcher);
    const onChange = vi.fn();
    renderWithProviders(<ProfileHarness onChange={onChange} />, { role: "guest" });
    await screen.findByRole("button", { name: "Planner" });
    const openSupport = () => {
      fireEvent.click(screen.getByRole("button", { name: "Planner" }));
      expect(
        within(screen.getByRole("group")).getByRole("button", { name: "Planner" }),
      ).toHaveAttribute("aria-current", "true");
      fireEvent.click(screen.getByRole("button", { name: "Support" }));
      return screen.getByRole("dialog", { name: "Sign in as Support" });
    };
    fireEvent.click(within(openSupport()).getByRole("button", { name: "Cancel" }));
    expect(fetcher.mock.calls.some(([url]) => url.includes("reviewer-session"))).toBe(false);
    const dialog = openSupport();
    fireEvent.change(within(dialog).getByLabelText("Support password"), {
      target: { value: "incorrect-fixture" },
    });
    fireEvent.click(within(dialog).getByRole("button", { name: "Sign in" }));
    expect(await within(dialog).findByRole("alert")).toHaveTextContent("not accepted");
    expect(screen.getByRole("button", { name: "Planner" })).toBeInTheDocument();
    expect(onChange).not.toHaveBeenCalled();
  });

  it("updates the UI only after the cookie confirms the selected role", async () => {
    const fetcher = vi
      .fn()
      .mockResolvedValueOnce(Response.json({ role: "planner" }))
      .mockResolvedValueOnce(Response.json({ role: "supervisor" }))
      .mockResolvedValueOnce(Response.json({ role: "supervisor" }));
    vi.stubGlobal("fetch", fetcher);
    const onChange = vi.fn();
    renderWithProviders(<ProfileHarness onChange={onChange} />, { role: "guest" });
    await screen.findByRole("button", { name: "Planner" });
    fireEvent.click(screen.getByRole("button", { name: "Planner" }));
    fireEvent.click(screen.getByRole("button", { name: "Supervisor" }));
    fireEvent.change(screen.getByLabelText("Supervisor password"), {
      target: { value: "fixture-supervisor" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Sign in" }));
    expect(await screen.findByRole("button", { name: "Supervisor" })).toBeInTheDocument();
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(onChange).toHaveBeenCalledWith("supervisor");
  });

  it("explains sign-in throttling without changing the active role", async () => {
    vi.stubGlobal(
      "fetch",
      vi
        .fn()
        .mockResolvedValueOnce(Response.json({ role: "planner" }))
        .mockResolvedValueOnce(
          new Response(null, { status: 429, headers: { "Retry-After": "60" } }),
        ),
    );
    const onChange = vi.fn();
    renderWithProviders(<ProfileHarness onChange={onChange} />, { role: "guest" });
    await screen.findByRole("button", { name: "Planner" });
    fireEvent.click(screen.getByRole("button", { name: "Planner" }));
    fireEvent.click(screen.getByRole("button", { name: "Support" }));
    fireEvent.change(screen.getByLabelText("Support password"), {
      target: { value: "fixture-support" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Sign in" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Too many sign-in attempts");
    expect(screen.getByRole("button", { name: "Planner" })).toBeInTheDocument();
    expect(onChange).not.toHaveBeenCalled();
  });
});
