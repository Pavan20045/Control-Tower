import { useSelector } from "react-redux";
import { SignInNotice } from "../auth/ReviewerAccess";
import { hasPlannerAccess, selectRole } from "../auth/authSlice";
import { ForecastingPage } from "./ForecastingPage";

export function ForecastingRoute() {
  const role = useSelector(selectRole);
  if (hasPlannerAccess(role)) return <ForecastingPage />;
  return (
    <section aria-labelledby="forecast-access">
      <h1 id="forecast-access">Forecasting</h1>
      {role === "guest" ? (
        <SignInNotice>Forecasting is available to Planner and Supervisor roles.</SignInNotice>
      ) : (
        <p>Forecasting is available to Planner and Supervisor roles.</p>
      )}
    </section>
  );
}
