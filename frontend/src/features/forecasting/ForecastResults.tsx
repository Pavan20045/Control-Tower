import { formatDateOnly, formatNumber, timeZoneLabel } from "../../utils/format";
import { ForecastChart } from "./ForecastChart";
import { ForecastProvenance, getDemoProvenance } from "./ForecastProvenance";
import type { DemandForecast } from "./forecastApi";
import styles from "./Forecasting.module.css";

const methodLabels = {
  moving_average: "Moving average",
  exponential_smoothing: "Exponential smoothing",
  intermittent: "Intermittent-demand forecast",
};

const trendLabels = {
  increasing: "Increasing",
  decreasing: "Decreasing",
  stable: "Stable",
  unknown: "Not determined",
};

function quantity(value: number | null, unit: string) {
  return value === null ? "Not available" : `${formatNumber(value)} ${unit}`;
}

export function ForecastResults({
  result,
  scopeLabel,
}: {
  result: DemandForecast;
  scopeLabel: string;
}) {
  const unit = result.uom?.trim() || "units";
  const ready = result.status === "ready";
  const demoHistory = getDemoProvenance(result.history_provenance) !== null;
  const showValidation =
    ready && result.reliability.validation_points > 0 && result.reliability.mae !== null;

  return (
    <section className={styles.results} aria-labelledby="forecast-results">
      <div className={styles.heading}>
        <h2 id="forecast-results">Forecast results</h2>
        <p>
          {scopeLabel} · {result.horizon_days} days · As of{" "}
          {formatDateOnly(result.as_of.slice(0, 10))} ({timeZoneLabel(result.timezone)})
        </p>
      </div>
      <ForecastProvenance provenance={result.history_provenance} />
      {!ready && <h3 className={styles.insufficient}>Insufficient historical data</h3>}
      <dl className={styles.metrics}>
        <div>
          <dt>Forecasted demand</dt>
          <dd>{quantity(ready ? result.forecast_total : null, unit)}</dd>
        </div>
        <div>
          <dt>Average daily demand</dt>
          <dd>{quantity(result.average_daily_demand, unit)}</dd>
        </div>
        <div>
          <dt>Historical demand trend</dt>
          <dd>{trendLabels[result.trend]}</dd>
        </div>
      </dl>
      <ForecastChart history={result.history} forecast={ready ? result.forecast : []} unit={unit} />
      <section className={styles.method} aria-labelledby="forecast-method">
        <h3 id="forecast-method">Methodology and reliability</h3>
        {result.method && (
          <p>
            <strong>{methodLabels[result.method]}</strong>
          </p>
        )}
        <p>{result.methodology}</p>
        <p>{result.reliability.message}</p>
        {showValidation && (
          <p>
            {demoHistory ? "Demo-inclusive validation" : "Validation"} mean absolute error (MAE):{" "}
            {quantity(result.reliability.mae, unit)} across{" "}
            {formatNumber(result.reliability.validation_points)} historical validation points.{" "}
            {demoHistory
              ? "This error includes synthetic demo data and does not measure real-world accuracy."
              : "This measures historical error, not a confidence interval."}
          </p>
        )}
        {result.notes.length > 0 && (
          <ul>
            {result.notes.map((note) => (
              <li key={note}>{note}</li>
            ))}
          </ul>
        )}
      </section>
    </section>
  );
}
