import { useSelector } from "react-redux";
import { useGetAuditLogsQuery } from "../features/audit/auditApi";
import { selectIsGuest } from "../features/auth/authSlice";
import { useGetLocationsQuery, useGetSkusQuery } from "../features/catalog/catalogApi";
import { DashboardActivity } from "../features/dashboard/DashboardActivity";
import { DashboardAttentionOrders } from "../features/dashboard/DashboardAttentionOrders";
import { DashboardExceptionChart } from "../features/dashboard/DashboardExceptionChart";
import { DashboardOrderStatusChart } from "../features/dashboard/DashboardOrderStatusChart";
import { useGetDashboardCountsQuery } from "../features/dashboard/dashboardApi";
import { useGetOrdersQuery } from "../features/orders/ordersApi";
import { useGetReceiptsQuery } from "../features/supply/supplyApi";
import { ViewState } from "../components/ViewState";
import { dateOfInstant, todayInTimeZone } from "../utils/format";
import styles from "./DashboardPage.module.css";

export function DashboardPage() {
  const countsQuery = useGetDashboardCountsQuery();
  // Only the attention list needs order rows; counts must come from the full dataset.
  const ordersQuery = useGetOrdersQuery({ page: 1, page_size: 5, sort: "risk" });
  const receiptsQuery = useGetReceiptsQuery({});
  const skusQuery = useGetSkusQuery();
  const locsQuery = useGetLocationsQuery();
  const isGuest = useSelector(selectIsGuest);
  const auditQuery = useGetAuditLogsQuery({ page: 1, page_size: 5 }, { skip: isGuest });
  const counts = countsQuery.data;

  const isLoading =
    countsQuery.isLoading ||
    ordersQuery.isLoading ||
    receiptsQuery.isLoading ||
    skusQuery.isLoading ||
    locsQuery.isLoading;

  if (isLoading) {
    return <ViewState state={{ status: "loading", label: "Loading Control Tower..." }} />;
  }

  const activeReceipts = (receiptsQuery.data ?? []).filter((receipt) =>
    ["PLANNED", "IN_TRANSIT"].includes(receipt.status),
  );
  const todayIso = todayInTimeZone();
  const delayedReceipts = activeReceipts.filter(
    (r) =>
      dateOfInstant(r.expected_arrival_time) < todayIso ||
      dateOfInstant(r.expected_arrival_time) > dateOfInstant(r.original_expected_arrival_time),
  );
  const kpis = [
    { icon: "◫", value: counts?.total_orders, label: "Total orders", color: "#3B82F6" },
    { icon: "⚡", value: counts?.active_orders, label: "Active orders", color: "#8B5CF6" },
    { icon: "⚠", value: counts?.open_exceptions, label: "Open exceptions", color: "#F59E0B" },
    {
      icon: "◉",
      value: counts?.high_critical_exceptions,
      label: "High / Critical",
      color: "#F43F5E",
    },
    { icon: "⛟", value: activeReceipts.length, label: "Active receipts", color: "#22D3EE" },
    { icon: "⏱", value: delayedReceipts.length, label: "Delayed / Overdue", color: "#10B981" },
    { icon: "⌖", value: locsQuery.data?.length, label: "Locations", color: "#8B5CF6" },
    { icon: "◰", value: skusQuery.data?.length, label: "SKUs", color: "#22D3EE" },
  ];

  return (
    <section className={styles.page}>
      <header className={styles.hero}>
        <h1 className={styles.heroTitle}>Control Tower Overview</h1>
        <p className={styles.heroSub}>Supply chain intelligence and fulfillment monitoring</p>
      </header>
      {countsQuery.isError && (
        <ViewState
          state={{
            status: "error",
            message: "Could not load total demand and exception counts.",
            onRetry: countsQuery.refetch,
          }}
        />
      )}
      <div className={styles.kpiGrid}>
        {kpis.map((k) => (
          <div key={k.label} className={styles.kpiCard}>
            <span className={styles.kpiIcon} style={{ color: k.color }} aria-hidden="true">
              {k.icon}
            </span>
            <div className={styles.kpiValue} style={{ color: k.color }}>
              {k.value ?? "—"}
            </div>
            <div className={styles.kpiLabel}>{k.label}</div>
          </div>
        ))}
      </div>
      {counts?.order_status_counts && counts.exception_type_counts && (
        <div className={styles.chartsGrid}>
          <DashboardOrderStatusChart
            counts={counts.order_status_counts}
            totalOrders={counts.total_orders}
          />
          <DashboardExceptionChart
            counts={counts.exception_type_counts}
            openCount={counts.open_exceptions}
          />
        </div>
      )}
      {ordersQuery.isError ? (
        <ViewState
          state={{
            status: "error",
            message: "Could not load orders requiring attention.",
            onRetry: ordersQuery.refetch,
          }}
        />
      ) : (
        <DashboardAttentionOrders orders={ordersQuery.data?.items ?? []} />
      )}
      <DashboardActivity
        activeReceipts={activeReceipts}
        recentLogs={auditQuery.data ?? []}
        isGuest={isGuest}
      />
    </section>
  );
}
