import { render, renderHook, act, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { Provider } from "react-redux";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";
import { store } from "../app/store";
import { setVerifiedRole } from "../features/auth/authSlice";
import { useIdempotentKey } from "../hooks/useIdempotentMutation";
import { OrdersListPage } from "../pages/OrdersListPage";

describe("useIdempotentKey", () => {
  it("reuses key across retries and renews on renewKey", () => {
    const { result } = renderHook(() => useIdempotentKey());
    const k1 = result.current.getKey();
    expect(result.current.getKey()).toBe(k1);
    act(() => result.current.renewKey());
    expect(result.current.getKey()).not.toBe(k1);
  });
});

describe("OrdersListPage", () => {
  it("hides New Order button for support role and syncs URL filters", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockImplementation((input: RequestInfo | URL) => {
        const url =
          typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
        const body = url.includes("/orders") ? { items: [], total: 0, page: 1, page_size: 20 } : [];
        return Promise.resolve(
          new Response(JSON.stringify(body), {
            status: 200,
            headers: { "Content-Type": "application/json" },
          }),
        );
      }),
    );

    act(() => {
      store.dispatch(setVerifiedRole("support"));
    });

    render(
      <Provider store={store}>
        <MemoryRouter initialEntries={["/orders?priority=HIGH"]}>
          <OrdersListPage />
        </MemoryRouter>
      </Provider>,
    );

    expect(screen.queryByRole("button", { name: "+ Create Order" })).not.toBeInTheDocument();
    const priorityBtn = screen.getByLabelText("Priority");
    expect(priorityBtn).toHaveTextContent("High");

    await userEvent.click(priorityBtn);
    await userEvent.click(screen.getByRole("option", { name: "Medium" }));
    expect(priorityBtn).toHaveTextContent("Medium");
  });
});
