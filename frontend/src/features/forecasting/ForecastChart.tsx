import { ChartPanel } from "../supervisor/ChartPanel";
import { Legend } from "../supervisor/Legend";
import { formatDateOnly, formatNumber } from "../../utils/format";
import type { DemandPoint } from "./forecastApi";
import styles from "./Forecasting.module.css";

type Props = { history: DemandPoint[]; forecast: DemandPoint[]; unit: string };
const bounds = { left: 56, right: 608, top: 20, bottom: 168 };

export function ForecastChart({ history, forecast, unit }: Props) {
  const points = [...history, ...forecast];
  const maximum = Math.max(1, ...points.map(({ quantity }) => quantity));
  const first = points[0]?.date;
  const last = points.at(-1)?.date;
  const from = first ? Date.parse(first) : 0;
  const range = last ? Math.max(1, Date.parse(last) - from) : 1;
  const x = (date: string) =>
    bounds.left + ((Date.parse(date) - from) / range) * (bounds.right - bounds.left);
  const y = (quantity: number) =>
    bounds.bottom - (quantity / maximum) * (bounds.bottom - bounds.top);
  const coordinates = (series: DemandPoint[]) =>
    series.map(({ date, quantity }) => `${x(date)},${y(quantity)}`).join(" ");
  const anchor = history.at(-1);

  return (
    <ChartPanel title="Historical vs. predicted demand" note={`Daily quantities in ${unit}.`}>
      <Legend
        items={[
          { label: "Historical demand", color: "var(--text-secondary)" },
          ...(forecast.length
            ? [{ label: "Predicted demand", color: "var(--accent-primary)" }]
            : []),
        ]}
      />
      {first ? (
        <>
          <svg
            className={styles.chart}
            viewBox="0 0 630 185"
            role="img"
            aria-label="Historical and forecast demand"
            aria-description="Historical demand uses a solid line. Predicted demand, when available, uses a dashed line. The data table lists exact values."
          >
            {[0, maximum / 2, maximum].map((tick) => (
              <g key={tick}>
                <line
                  x1={bounds.left}
                  y1={y(tick)}
                  x2={bounds.right}
                  y2={y(tick)}
                  className={styles.gridLine}
                />
                <text x={bounds.left - 7} y={y(tick) + 4} textAnchor="end">
                  {formatNumber(tick)}
                </text>
              </g>
            ))}
            <polyline
              points={coordinates(history)}
              className={styles.historyLine}
              vectorEffect="non-scaling-stroke"
            />
            {history.length === 1 && anchor && (
              <circle
                cx={x(anchor.date)}
                cy={y(anchor.quantity)}
                r={4}
                className={styles.historyDot}
              />
            )}
            {forecast.length > 0 && (
              <polyline
                points={coordinates(anchor ? [anchor, ...forecast] : forecast)}
                className={styles.forecastLine}
                vectorEffect="non-scaling-stroke"
              />
            )}
          </svg>
          <p className={styles.axisDates}>
            <span>{formatDateOnly(first)}</span>
            {last !== first && <span>{formatDateOnly(last)}</span>}
          </p>
          <details className={styles.dataDetails}>
            <summary>View daily demand data</summary>
            <div
              className={styles.tableScroll}
              tabIndex={0}
              aria-label="Scrollable daily demand data"
            >
              <table>
                <caption>Daily demand ({unit})</caption>
                <thead>
                  <tr>
                    <th scope="col">Date</th>
                    <th scope="col">Series</th>
                    <th scope="col">Quantity</th>
                  </tr>
                </thead>
                <tbody>
                  {points.map((point, index) => {
                    const series = index < history.length ? "Historical" : "Predicted";
                    return (
                      <tr key={`${series}-${point.date}`}>
                        <th scope="row">{formatDateOnly(point.date)}</th>
                        <td>{series}</td>
                        <td>{formatNumber(point.quantity)}</td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </details>
        </>
      ) : (
        <p>No recorded demand in this scope.</p>
      )}
    </ChartPanel>
  );
}
