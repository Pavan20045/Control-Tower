import { lazy, Suspense, useEffect, useRef } from "react";
import { useSelector } from "react-redux";
import { Link, Navigate, Route, Routes, useLocation, useNavigate } from "react-router-dom";
import { AppShell } from "./components/AppShell";
import { selectRole } from "./features/auth/authSlice";
import { SignInNotice } from "./features/auth/ReviewerAccess";
import { roleHome } from "./features/auth/reviewerRoles";
import { ReviewerGate } from "./features/auth/ReviewerGate";

const OrdersListPage = lazy(() =>
  import("./pages/OrdersListPage").then((m) => ({ default: m.OrdersListPage })),
);
const OrderDetailPage = lazy(() =>
  import("./pages/OrderDetailPage").then((m) => ({ default: m.OrderDetailPage })),
);
const SupplyPage = lazy(() =>
  import("./pages/SupplyPage").then((m) => ({ default: m.SupplyPage })),
);
const ExceptionsPage = lazy(() =>
  import("./pages/ExceptionsPage").then((m) => ({ default: m.ExceptionsPage })),
);
const AiReviewPage = lazy(() =>
  import("./pages/AiReviewPage").then((m) => ({ default: m.AiReviewPage })),
);
const SkusPage = lazy(() => import("./pages/SkusPage").then((m) => ({ default: m.SkusPage })));
const SkuDetailPage = lazy(() =>
  import("./pages/SkuDetailPage").then((m) => ({ default: m.SkuDetailPage })),
);
const LocationsPage = lazy(() =>
  import("./pages/LocationsPage").then((m) => ({ default: m.LocationsPage })),
);
const LocationDetailPage = lazy(() =>
  import("./pages/LocationDetailPage").then((m) => ({ default: m.LocationDetailPage })),
);
const AuditLogPage = lazy(() =>
  import("./pages/AuditLogPage").then((m) => ({ default: m.AuditLogPage })),
);
const DashboardPage = lazy(() =>
  import("./pages/DashboardPage").then((m) => ({ default: m.DashboardPage })),
);
const ProcurementPage = lazy(() =>
  import("./pages/ProcurementPage").then((m) => ({ default: m.ProcurementPage })),
);

const ForecastingRoute = lazy(() =>
  import("./features/forecasting/ForecastingRoute").then((m) => ({ default: m.ForecastingRoute })),
);

const SupervisorDashboardPage = lazy(() =>
  import("./features/supervisor/SupervisorDashboardPage").then((m) => ({
    default: m.SupervisorDashboardPage,
  })),
);

function SupervisorRoute() {
  const role = useSelector(selectRole);
  if (role === "supervisor") return <SupervisorDashboardPage />;
  return (
    <section aria-labelledby="supervisor-access-heading">
      <h1 id="supervisor-access-heading">Supervisor Dashboard</h1>
      {role === "guest" ? (
        <SignInNotice role="supervisor">
          Sign in with a Supervisor credential to view operational analytics.
        </SignInNotice>
      ) : (
        <p>
          This dashboard is limited to the Supervisor role.{" "}
          <Link to="/dashboard">View the general dashboard</Link>.
        </p>
      )}
    </section>
  );
}

export function App() {
  const navigate = useNavigate();
  const role = useSelector(selectRole);
  const { pathname } = useLocation();
  const initialHome = useRef(pathname === "/");

  useEffect(() => {
    // The public landing redirects immediately. When an existing Supervisor cookie
    // resolves after that transition, still take them to their home, not from a deep link.
    if (!initialHome.current || role !== "supervisor") return;
    initialHome.current = false;
    if (pathname === "/" || pathname === "/orders") navigate("/supervisor", { replace: true });
  }, [navigate, pathname, role]);
  return (
    <ReviewerGate onRoleChange={(verified) => navigate(roleHome(verified), { replace: true })}>
      {(onReviewerSignOut, onSelectRole) => (
        <AppShell onReviewerSignOut={onReviewerSignOut} onSelectRole={onSelectRole}>
          <Suspense fallback={<p>Loading page...</p>}>
            <Routes>
              <Route path="/" element={<Navigate to={roleHome(role)} replace />} />
              <Route path="/supervisor" element={<SupervisorRoute />} />
              <Route path="/orders" element={<OrdersListPage />} />
              <Route path="/orders/:orderReference" element={<OrderDetailPage />} />
              <Route path="/supply" element={<SupplyPage />} />
              <Route path="/exceptions" element={<ExceptionsPage />} />
              <Route path="/ai" element={<AiReviewPage />} />
              <Route path="/forecasting" element={<ForecastingRoute />} />
              <Route path="/skus" element={<SkusPage />} />
              <Route path="/skus/:id" element={<SkuDetailPage />} />
              <Route path="/locations" element={<LocationsPage />} />
              <Route path="/locations/:id" element={<LocationDetailPage />} />
              <Route path="/audit" element={<AuditLogPage />} />
              <Route path="/dashboard" element={<DashboardPage />} />
              <Route path="/procurement" element={<ProcurementPage />} />
            </Routes>
          </Suspense>
        </AppShell>
      )}
    </ReviewerGate>
  );
}
