import { lazy, Suspense } from "react";
import { Navigate, Route, Routes } from "react-router-dom";
import { AppHeader } from "./components/AppHeader";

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

export function App() {
  return (
    <div>
      <AppHeader />
      <main style={{ maxWidth: 1200, margin: "0 auto", padding: "1.25rem" }}>
        <Suspense fallback={<p>Loading page...</p>}>
          <Routes>
            <Route path="/" element={<Navigate to="/orders" replace />} />
            <Route path="/orders" element={<OrdersListPage />} />
            <Route path="/orders/:id" element={<OrderDetailPage />} />
            <Route path="/supply" element={<SupplyPage />} />
            <Route path="/exceptions" element={<ExceptionsPage />} />
            <Route path="/ai" element={<AiReviewPage />} />
          </Routes>
        </Suspense>
      </main>
    </div>
  );
}
