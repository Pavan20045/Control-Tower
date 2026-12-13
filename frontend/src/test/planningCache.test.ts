import { waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { baseApi } from "../app/baseApi";
import { store } from "../app/store";
import { setVerifiedRole } from "../features/auth/authSlice";
import { auditApi } from "../features/audit/auditApi";
import { dashboardApi } from "../features/dashboard/dashboardApi";
import { exceptionsApi } from "../features/exceptions/exceptionsApi";
import { ordersApi } from "../features/orders/ordersApi";
import { procurementApi } from "../features/procurement/procurementApi";
import { supplyApi } from "../features/supply/supplyApi";
import { outboundApi } from "../features/supply/outboundApi";

const orders = ordersApi.endpoints;
const dashboardOrders = { page: 1, page_size: 5, sort: "risk" };
const json = (body: unknown, status = 200) =>
  new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });

function mockPlanningFetch(conflict: boolean) {
  let revision = 1;
  return vi.fn(async (request: Request) => {
    const { pathname } = new URL(request.url);
    const path = pathname.replace("/api/v1", "");
    if (request.method === "PATCH") {
      revision++;
      return conflict
        ? json({ error: { message: "Version conflict" } }, 409)
        : json({ version: 2 });
    }
    if (path === "/orders/1" || path === "/orders/by-number") {
      return json({ id: path.endsWith("1") ? 1 : 2, version: revision });
    }
    if (path === "/dashboard/counts") return json({ total_orders: revision });
    if (path === "/orders") return json({ total: revision });
    if (path === "/outbound") return json({ summary: { total_ready_qty: revision } });
    if (path === "/audit-logs" || path === "/exceptions") return json([{ id: revision }]);
    throw new Error("Unexpected mock request: " + path);
  });
}

async function subscribePlanning() {
  const orderA = store.dispatch(orders.getOrder.initiate(1));
  const orderB = store.dispatch(orders.getOrder.initiate("O-2002"));
  const list = store.dispatch(orders.getOrders.initiate(dashboardOrders));
  const queue = store.dispatch(outboundApi.endpoints.getOutbound.initiate({}));
  const exceptions = store.dispatch(exceptionsApi.endpoints.getExceptions.initiate({}));
  const counts = store.dispatch(dashboardApi.endpoints.getDashboardCounts.initiate());
  const audit = store.dispatch(auditApi.endpoints.getAuditLogs.initiate({}));
  const subscriptions = [orderA, orderB, list, queue, exceptions, audit, counts];
  await Promise.all(subscriptions.map((query) => query.unwrap()));
  return subscriptions;
}

afterEach(() => {
  store.dispatch(setVerifiedRole("planner"));
  store.dispatch(baseApi.util.resetApiState());
  vi.unstubAllGlobals();
});

describe("planning cache", () => {
  it.each([false, true])(
    "refreshes both active orders and dashboard/outbound after update (conflict=%s)",
    async (conflict) => {
      const fetchMock = mockPlanningFetch(conflict);
      vi.stubGlobal("fetch", fetchMock);
      const subscriptions = await subscribePlanning();
      try {
        expect(fetchMock).toHaveBeenCalledTimes(7);
        const mutation = await store.dispatch(
          orders.updateOrder.initiate({ id: 1, body: { version: 1 } }),
        );
        if (conflict) expect(mutation).toMatchObject({ error: { status: 409 } });
        else expect(mutation).toMatchObject({ data: { version: 2 } });
        await waitFor(() => {
          expect(orders.getOrder.select(1)(store.getState()).data?.version).toBe(2);
          expect(orders.getOrder.select("O-2002")(store.getState()).data?.version).toBe(2);
          expect(orders.getOrders.select(dashboardOrders)(store.getState()).data?.total).toBe(2);
          expect(
            outboundApi.endpoints.getOutbound.select({})(store.getState()).data?.summary
              .total_ready_qty,
          ).toBe(2);
          expect(
            dashboardApi.endpoints.getDashboardCounts.select()(store.getState()).data?.total_orders,
          ).toBe(2);
          expect(fetchMock).toHaveBeenCalledTimes(15);
        });
      } finally {
        subscriptions.forEach((query) => query.unsubscribe());
      }
    },
  );

  it("refreshes Procurement, receipt progress, inventory and planning readers after a partial receipt", async () => {
    let revision = 1;
    const mockFetch = vi.fn(async (request: Request) => {
      const path = new URL(request.url).pathname.replace("/api/v1", "");
      if (path === "/receipts/51/receive") {
        revision++;
        return json({ id: 51, received_qty: revision });
      }
      if (path === "/receipts") return json([{ id: 51, received_qty: revision }]);
      if (path === "/inventory") return json([{ id: 7, on_hand_qty: revision }]);
      if (path === "/purchase-orders") return json([{ id: 42, version: revision }]);
      if (path === "/dashboard/counts") return json({ total_orders: revision });
      if (path === "/audit-logs") return json([{ id: revision }]);
      throw new Error("Unexpected mock request: " + path);
    });
    vi.stubGlobal("fetch", mockFetch);
    const receipts = supplyApi.endpoints.getReceipts;
    const inventory = supplyApi.endpoints.getInventory;
    const purchaseOrders = procurementApi.endpoints.getPurchaseOrders;
    const counts = dashboardApi.endpoints.getDashboardCounts;
    const audit = auditApi.endpoints.getAuditLogs;
    const subscriptions = [
      store.dispatch(receipts.initiate({})),
      store.dispatch(inventory.initiate({})),
      store.dispatch(purchaseOrders.initiate({})),
      store.dispatch(counts.initiate()),
      store.dispatch(audit.initiate({})),
    ];
    try {
      await Promise.all(subscriptions.map((query) => query.unwrap()));
      await store
        .dispatch(
          supplyApi.endpoints.receiveReceipt.initiate({
            id: 51,
            version: 1,
            quantity: 1,
            idempotencyKey: "partial-receipt-test",
          }),
        )
        .unwrap();
      await waitFor(() => {
        const state = store.getState();
        expect(receipts.select({})(state).data?.[0].received_qty).toBe(2);
        expect(inventory.select({})(state).data?.[0].on_hand_qty).toBe(2);
        expect(purchaseOrders.select({})(state).data?.[0].version).toBe(2);
        expect(counts.select()(state).data?.total_orders).toBe(2);
        expect(audit.select({})(state).data?.[0].id).toBe(2);
      });
    } finally {
      subscriptions.forEach((query) => query.unsubscribe());
    }
  });

  it("clears authorized cached results after a verified role change", async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(json({ version: 1 }))
      .mockResolvedValueOnce(json({ version: 2 }));
    vi.stubGlobal("fetch", fetchMock);
    const previous = store.dispatch(orders.getOrder.initiate(1));
    expect(await previous.unwrap()).toMatchObject({ version: 1 });
    store.dispatch(setVerifiedRole("support"));
    expect(orders.getOrder.select(1)(store.getState()).data).toBeUndefined();
    const next = store.dispatch(orders.getOrder.initiate(1));
    expect(await next.unwrap()).toMatchObject({ version: 2 });
    previous.unsubscribe();
    next.unsubscribe();
  });
});
