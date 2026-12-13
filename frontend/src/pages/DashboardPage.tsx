import { orderDetailPath } from "../features/orders/orderPaths";
import { SignInNotice } from "../features/auth/ReviewerAccess";
import { useSelector } from "react-redux";
import { selectIsGuest } from "../features/auth/authSlice";
import { Link } from "react-router-dom";
import { useGetAuditLogsQuery } from "../features/audit/auditApi";
import { useGetLocationsQuery, useGetSkusQuery } from "../features/catalog/catalogApi";
import { useGetExceptionsQuery } from "../features/exceptions/exceptionsApi";
import { useGetOrdersQuery } from "../features/orders/ordersApi";
import { useGetReceiptsQuery } from "../features/supply/supplyApi";
import { ViewState } from "../components/ViewState";
import { dateOfInstant, formatDateOnly, todayInTimeZone } from "../utils/format";
import styles from "./DashboardPage.module.css";

const STATUS_COLORS: Record<string, string> = {
  CONFIRMED: "#865D36",
  FULFILLING: "#93785B",
  PARTIALLY_SHIPPED: "#AC8968",
  SHIPPED: "#15803D",
  CANCELED: "#DC2626",
  DRAFT: "#A69080",
};

const EXC_COLORS: Record<string, string> = {
  BACKORDER: "#DC2626",
  LATE_PROMISE: "#B45309",
  CANCELED_RECEIPT: "#865D36",
  HIGH_PRIORITY_SHORTAGE: "#93785B",
  DELAYED_RECEIPT: "#AC8968",
};

export function DashboardPage() {
  const ordersQuery = useGetOrdersQuery({ page: 1, page_size: 100, sort: "risk" });
  const excQuery = useGetExceptionsQuery({ status: "open", page: 1, page_size: 100 });
  const receiptsQuery = useGetReceiptsQuery({});
  const skusQuery = useGetSkusQuery();
  const locsQuery = useGetLocationsQuery();
  const isGuest = useSelector(selectIsGuest);
  const auditQuery = useGetAuditLogsQuery({ page: 1, page_size: 5 }, { skip: isGuest });

  const isLoading =
    ordersQuery.isLoading ||
    excQuery.isLoading ||
    receiptsQuery.isLoading ||
    skusQuery.isLoading ||
    locsQuery.isLoading;

  if (isLoading) {
    return <ViewState state={{ status: "loading", label: "Loading Control Tower..." }} />;
  }

  const orders = ordersQuery.data?.items ?? [];
  const totalOrders = ordersQuery.data?.total ?? orders.length;
  const activeOrders = orders.filter((o) =>
    ["CONFIRMED", "FULFILLING", "PARTIALLY_SHIPPED"].includes(o.status),
  );
  const openExcs = excQuery.data ?? [];
  const highExcs = openExcs.filter((e) => e.severity === "HIGH" || e.severity === "CRITICAL");
  const receipts = receiptsQuery.data ?? [];
  const activeReceipts = receipts.filter((r) => ["PLANNED", "IN_TRANSIT"].includes(r.status));
  const todayIso = todayInTimeZone();
  const delayedReceipts = activeReceipts.filter(
    (r) =>
      dateOfInstant(r.expected_arrival_time) < todayIso ||
      dateOfInstant(r.expected_arrival_time) > dateOfInstant(r.original_expected_arrival_time),
  );

  const statusCounts = orders.reduce<Record<string, number>>((acc, o) => {
    acc[o.status] = (acc[o.status] ?? 0) + 1;
    return acc;
  }, {});

  const excTypeCounts = openExcs.reduce<Record<string, number>>((acc, e) => {
    acc[e.type] = (acc[e.type] ?? 0) + 1;
    return acc;
  }, {});

  const maxExc = Math.max(1, ...Object.values(excTypeCounts));
  const attentionOrders = orders.filter((o) => o.risk_score > 0).slice(0, 5);
  const recentLogs = auditQuery.data ?? [];

  const kpis = [
    { icon: "◫", value: totalOrders, label: "Total orders", color: "#3B82F6" },
    { icon: "⚡", value: activeOrders.length, label: "Active orders", color: "#8B5CF6" },
    { icon: "⚠", value: openExcs.length, label: "Open exceptions", color: "#F59E0B" },
    { icon: "◉", value: highExcs.length, label: "High / Critical", color: "#F43F5E" },
    { icon: "⛟", value: activeReceipts.length, label: "Active receipts", color: "#22D3EE" },
    { icon: "⏱", value: delayedReceipts.length, label: "Delayed / Overdue", color: "#10B981" },
    { icon: "⌖", value: locsQuery.data?.length ?? 0, label: "Locations", color: "#8B5CF6" },
    { icon: "◰", value: skusQuery.data?.length ?? 0, label: "SKUs", color: "#22D3EE" },
  ];

  // SVG Donut segments
  const radius = 58;
  const circumference = 2 * Math.PI * radius;
  const statusEntries = Object.entries(statusCounts);
  let offset = 0;

  return (
    <section className={styles.page}>
      <header className={styles.hero}>
        <h1 className={styles.heroTitle}>Control Tower Overview</h1>
        <p className={styles.heroSub}>Supply chain intelligence and fulfillment monitoring</p>
      </header>

      <div className={styles.kpiGrid}>
        {kpis.map((k) => (
          <div key={k.label} className={styles.kpiCard}>
            <span className={styles.kpiIcon} style={{ color: k.color }} aria-hidden="true">
              {k.icon}
            </span>
            <div className={styles.kpiValue} style={{ color: k.color }}>
              {k.value}
            </div>
            <div className={styles.kpiLabel}>{k.label}</div>
          </div>
        ))}
      </div>

      <div className={styles.chartsGrid}>
        <div className={styles.card}>
          <div className={styles.cardHeader}>
            <h2 className={styles.cardTitle}>Order status</h2>
          </div>
          <div className={styles.donutWrap}>
            <svg
              width="160"
              height="160"
              viewBox="0 0 160 160"
              role="img"
              aria-label="Order status distribution"
            >
              <circle
                cx="80"
                cy="80"
                r={radius}
                fill="none"
                stroke="var(--bg-elevated)"
                strokeWidth="18"
              />
              {statusEntries.map(([st, cnt]) => {
                const seg = totalOrders > 0 ? (cnt / totalOrders) * circumference : 0;
                const dashOffset = -offset;
                offset += seg;
                return (
                  <circle
                    key={st}
                    cx="80"
                    cy="80"
                    r={radius}
                    fill="none"
                    stroke={STATUS_COLORS[st] ?? "#3B82F6"}
                    strokeWidth="18"
                    strokeDasharray={`${seg} ${circumference - seg}`}
                    strokeDashoffset={dashOffset}
                    transform="rotate(-90 80 80)"
                  />
                );
              })}
              <text
                x="80"
                y="76"
                textAnchor="middle"
                fill="var(--text-primary)"
                fontSize="24"
                fontWeight="700"
              >
                {totalOrders}
              </text>
              <text x="80" y="96" textAnchor="middle" fill="var(--text-secondary)" fontSize="11">
                Total orders
              </text>
            </svg>
            <div className={styles.legendList}>
              {statusEntries.map(([st, cnt]) => (
                <Link key={st} to={`/orders?status=${st}`} className={styles.legendItem}>
                  <span className={styles.legendLeft}>
                    <span
                      className={styles.dot}
                      style={{ background: STATUS_COLORS[st] ?? "#3B82F6" }}
                    />
                    <span>{st.replace(/_/g, " ")}</span>
                  </span>
                  <strong>{cnt}</strong>
                </Link>
              ))}
            </div>
          </div>
        </div>

        <div className={styles.card}>
          <div className={styles.cardHeader}>
            <h2 className={styles.cardTitle}>Exception distribution</h2>
            <span style={{ color: "var(--color-warning)", fontWeight: 600 }}>
              {openExcs.length} Open
            </span>
          </div>
          <div className={styles.barList}>
            {Object.entries(excTypeCounts).map(([tp, cnt]) => (
              <Link key={tp} to={`/exceptions?type=${tp}`} className={styles.barRow}>
                <div className={styles.barMeta}>
                  <span>{tp.replace(/_/g, " ")}</span>
                  <strong>{cnt}</strong>
                </div>
                <div className={styles.barTrack}>
                  <div
                    className={styles.barFill}
                    style={{
                      width: `${Math.round((cnt / maxExc) * 100)}%`,
                      background: EXC_COLORS[tp] ?? "#3B82F6",
                    }}
                  />
                </div>
              </Link>
            ))}
          </div>
        </div>
      </div>

      <div className={styles.card}>
        <div className={styles.cardHeader}>
          <h2 className={styles.cardTitle}>Orders requiring attention</h2>
          <Link to="/orders?sort=risk">View all</Link>
        </div>
        {attentionOrders.length === 0 ? (
          <p style={{ margin: 0, color: "var(--text-secondary)" }}>No orders at risk.</p>
        ) : (
          <div className={styles.tableWrap}>
            <table className={styles.table}>
              <thead>
                <tr>
                  <th>Order</th>
                  <th>Customer</th>
                  <th>Priority</th>
                  <th>Requested</th>
                  <th>Promised</th>
                  <th>Risk</th>
                </tr>
              </thead>
              <tbody>
                {attentionOrders.map((o) => (
                  <tr key={o.id}>
                    <td>
                      <Link to={orderDetailPath(o.order_number)}>{o.order_number}</Link>
                    </td>
                    <td>{o.customer_name}</td>
                    <td>{o.priority}</td>
                    <td>{formatDateOnly(o.requested_ship_date)}</td>
                    <td>{formatDateOnly(o.promised_date)}</td>
                    <td>{o.risk_score}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      <div className={styles.chartsGrid}>
        <div className={styles.card}>
          <div className={styles.cardHeader}>
            <h2 className={styles.cardTitle}>Upcoming &amp; Overdue Receipts</h2>
            <Link to="/supply?tab=receipts">View all</Link>
          </div>
          {activeReceipts.length === 0 ? (
            <p style={{ margin: 0, color: "var(--text-secondary)" }}>No active inbound receipts.</p>
          ) : (
            <div className={styles.legendList}>
              {activeReceipts.slice(0, 5).map((r) => (
                <Link
                  key={r.id}
                  to={
                    "/supply?" + new URLSearchParams({ tab: "receipts", receipt: r.receipt_code })
                  }
                  className={styles.legendItem}
                >
                  <span>
                    {r.receipt_code} — {r.status}
                  </span>
                  <span>{formatDateOnly(dateOfInstant(r.expected_arrival_time))}</span>
                </Link>
              ))}
            </div>
          )}
        </div>

        <div className={styles.card}>
          <div className={styles.cardHeader}>
            <h2 className={styles.cardTitle}>Recent Activities</h2>
            <Link to="/audit">View all</Link>
          </div>
          {isGuest ? (
            <SignInNotice>Sign in to view recent operational and AI activity.</SignInNotice>
          ) : (
            <div className={styles.legendList}>
              {recentLogs.map((a) => (
                <Link key={a.id} to="/audit" className={styles.legendItem}>
                  <span>{a.activity_label ?? a.action}</span>
                  <span>{a.entity_label ?? a.entity_type + " #" + a.entity_id}</span>
                </Link>
              ))}
            </div>
          )}
        </div>
      </div>
    </section>
  );
}
