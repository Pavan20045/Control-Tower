import { lazy, Suspense } from "react";
import { Navigate, Route, Routes } from "react-router-dom";
import { AppShell } from "./components/AppShell";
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

export function App() {
  return (
    <ReviewerGate>
      {(onReviewerSignOut, onReviewerSignIn) => (
        <AppShell onReviewerSignOut={onReviewerSignOut} onReviewerSignIn={onReviewerSignIn}>
          <Suspense fallback={<p>Loading page...</p>}>
            <Routes>
              <Route path="/" element={<Navigate to="/orders" replace />} />
              <Route path="/orders" element={<OrdersListPage />} />
              <Route path="/orders/:orderReference" element={<OrderDetailPage />} />
              <Route path="/supply" element={<SupplyPage />} />
              <Route path="/exceptions" element={<ExceptionsPage />} />
              <Route path="/ai" element={<AiReviewPage />} />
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
