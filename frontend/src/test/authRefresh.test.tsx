import { act, fireEvent, screen, waitFor } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { useLocation } from "react-router-dom";
import { App } from "../App";
import { baseApi } from "../app/baseApi";
import { store } from "../app/store";
import { setVerifiedRole } from "../features/auth/authSlice";
import { markReviewerSession } from "../features/auth/reviewerSession";
import { ordersApi } from "../features/orders/ordersApi";
import { renderWithProviders } from "./testUtils";

const auditRoute = "/audit?entity_type=order&action=ORDER_CREATE&page=2";

function AppWithLocation() {
  const { pathname, search } = useLocation();
  return (
    <>
      <div data-testid="url">{pathname + search}</div>
      <App />
    </>
  );
}

function deferred<T>() {
  let resolve!: (value: T) => void;
  const promise = new Promise<T>((finish) => {
    resolve = finish;
  });
  return { promise, resolve };
}

function mockAuditRestore(restore: Promise<Response>) {
  const api = vi.fn(async (request: Request) => {
    expect(request.credentials).toBe("include");
    const { pathname, searchParams } = new URL(request.url);
    expect(pathname.endsWith("/audit-logs")).toBe(true);
    expect(searchParams.get("entity_type")).toBe("order");
    expect(searchParams.get("action")).toBe("ORDER_CREATE");
    expect(searchParams.get("page")).toBe("2");
    return Response.json([]);
  });
  vi.stubGlobal(
    "fetch",
    vi.fn((input: string | Request) => (typeof input === "string" ? restore : api(input))),
  );
  return api;
}

afterEach(() => {
  markReviewerSession(false);
  store.dispatch(setVerifiedRole("guest"));
  store.dispatch(baseApi.util.resetApiState());
  vi.unstubAllGlobals();
});

it.each(["planner", "support", "supervisor"] as const)(
  "verifies %s before mounting a permitted deep link, retaining its query string",
  async (role) => {
    await import("../pages/AuditLogPage");
    const restore = deferred<Response>();
    const api = mockAuditRestore(restore.promise);
    renderWithProviders(<AppWithLocation />, { role: "guest", route: auditRoute });
    expect(screen.getByText("Checking your session…")).toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: "Audit Log" })).not.toBeInTheDocument();
    expect(api).not.toHaveBeenCalled();
    await act(async () => {
      restore.resolve(Response.json({ role }));
      await vi.dynamicImportSettled();
    });
    expect(await screen.findByText("No audit logs found.")).toBeInTheDocument();
    expect(screen.getByTestId("url")).toHaveTextContent(auditRoute);
    expect(api).toHaveBeenCalledTimes(1);
  },
);

it("falls back to public read-only mode after a temporary restore failure and offers retry", async () => {
  let checkCount = 0;
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: string | Request) => {
      if (typeof input === "string") {
        checkCount++;
        return checkCount === 1
          ? new Response(null, { status: 503 })
          : Response.json({ role: "planner" });
      }
      return Response.json([]);
    }),
  );
  renderWithProviders(<AppWithLocation />, { role: "guest", route: auditRoute });
  expect(await screen.findByText(/Browsing in read-only mode/)).toBeInTheDocument();
  expect(await screen.findByText(/Sign in to view the audit trail/)).toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: "Retry session" }));
  expect(await screen.findByText("No audit logs found.")).toBeInTheDocument();
  expect(screen.getByTestId("url")).toHaveTextContent(auditRoute);
});

it("deduplicates concurrent endpoint 401s and preserves a role that /me still verifies", async () => {
  markReviewerSession(true);
  store.dispatch(setVerifiedRole("planner"));
  const restore = deferred<Response>();
  const fetchMock = vi.fn((input: string | Request) =>
    typeof input === "string"
      ? restore.promise
      : Promise.resolve(new Response(null, { status: 401 })),
  );
  vi.stubGlobal("fetch", fetchMock);
  const first = store.dispatch(ordersApi.endpoints.getOrder.initiate(1));
  const second = store.dispatch(ordersApi.endpoints.getOrder.initiate(2));
  try {
    await waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(3));
    restore.resolve(Response.json({ role: "planner" }));
    await Promise.all([first, second]);
    expect(fetchMock.mock.calls.filter(([input]) => typeof input === "string")).toHaveLength(1);
    expect(store.getState().auth.role).toBe("planner");
  } finally {
    first.unsubscribe();
    second.unsubscribe();
  }
});

it("ignores responses from a previous role and only loses access if /me confirms expiry", async () => {
  markReviewerSession(true);
  store.dispatch(setVerifiedRole("supervisor"));
  const old = deferred<Response>();
  vi.stubGlobal(
    "fetch",
    vi.fn((input: string | Request) =>
      typeof input === "string" ? Promise.resolve(Response.json({ role: "guest" })) : old.promise,
    ),
  );
  const beforeSwitch = store.dispatch(ordersApi.endpoints.getOrder.initiate(1));
  markReviewerSession(true);
  store.dispatch(setVerifiedRole("support"));
  old.resolve(Response.json({ id: 1, customer_name: "Old role result" }));
  await beforeSwitch;
  expect(ordersApi.endpoints.getOrder.select(1)(store.getState()).data).toBeUndefined();
  expect(store.getState().auth.role).toBe("support");
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: string | Request) =>
      typeof input === "string"
        ? Response.json({ role: "guest" })
        : new Response(null, { status: 401 }),
    ),
  );
  const afterSwitch = store.dispatch(ordersApi.endpoints.getOrder.initiate(2));
  await afterSwitch;
  expect(store.getState().auth.role).toBe("guest");
  beforeSwitch.unsubscribe();
  afterSwitch.unsubscribe();
});

it("verifies a cross-tab signal before changing role and never redirects that tab", async () => {
  const channel = new EventTarget();
  const makeChannel = vi.fn(function () {
    return Object.assign(channel, { postMessage: vi.fn(), close: vi.fn() });
  });
  vi.stubGlobal("BroadcastChannel", makeChannel);
  let verified = "planner";
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: string | Request) =>
      typeof input === "string" ? Response.json({ role: verified }) : Response.json([]),
    ),
  );
  renderWithProviders(<AppWithLocation />, { role: "guest", route: auditRoute });
  expect(await screen.findByRole("button", { name: "Planner" })).toBeInTheDocument();
  expect(makeChannel).toHaveBeenCalledWith("deepfabric-reviewer");
  verified = "support";
  await act(async () => {
    channel.dispatchEvent(new MessageEvent("message", { data: "reviewer-session-changed" }));
  });
  expect(await screen.findByRole("button", { name: "Support" })).toBeInTheDocument();
  expect(screen.getByTestId("url")).toHaveTextContent(auditRoute);
  verified = "guest";
  await act(async () => {
    channel.dispatchEvent(new MessageEvent("message", { data: "reviewer-session-changed" }));
  });
  expect(await screen.findByText(/Sign in to view the audit trail/)).toBeInTheDocument();
  expect(screen.getByTestId("url")).toHaveTextContent(auditRoute);
});
