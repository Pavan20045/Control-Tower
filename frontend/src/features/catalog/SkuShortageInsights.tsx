import { useSelector } from "react-redux";
import { useGenerateShortageInsightsMutation } from "../ai/aiApi";
import { selectRole } from "../auth/authSlice";
import { useReviewerSignIn } from "../auth/ReviewerAccess";
import { parseApiError } from "../../utils/errors";

export function SkuShortageInsights({ skuId }: { skuId: number }) {
  const role = useSelector(selectRole);
  const signIn = useReviewerSignIn();
  const [
    generateInsights,
    {
      data: insightsData,
      isLoading: loadingInsights,
      isError: insightsError,
      error: insightsErrObj,
    },
  ] = useGenerateShortageInsightsMutation();

  return (
    <div style={{ marginBottom: "1rem" }}>
      <button
        type="button"
        disabled={loadingInsights || !Number.isFinite(skuId)}
        onClick={role === "guest" ? signIn : () => generateInsights(skuId)}
      >
        {loadingInsights ? "Analyzing..." : "Generate Shortage Insights"}
      </button>
      {loadingInsights && (
        <p style={{ color: "var(--text-muted)", marginTop: "0.5rem" }}>Analyzing SKU shortage...</p>
      )}
      {insightsError && (
        <div
          role="alert"
          style={{
            color: "var(--color-danger)",
            marginTop: "0.5rem",
            display: "flex",
            gap: "0.75rem",
            alignItems: "center",
          }}
        >
          <span>{parseApiError(insightsErrObj).message}</span>
          <button type="button" onClick={() => generateInsights(skuId)}>
            Retry
          </button>
        </div>
      )}
      {insightsData && (
        <div
          style={{
            marginTop: "0.75rem",
            padding: "0.75rem",
            border: "1px solid var(--border-default)",
            borderRadius: 8,
          }}
        >
          {insightsData.insights.length === 0 ? (
            <p style={{ margin: 0 }}>No active shortage for this SKU.</p>
          ) : (
            insightsData.insights.map((ins) => (
              <div key={ins.sku_id}>
                <strong>
                  {ins.risk_level} — Shortage: {ins.shortage_qty}
                </strong>
                <p style={{ margin: "0.25rem 0" }}>
                  Orders: {ins.affected_orders.join(", ") || "—"} | Causes: {ins.causes.join(", ")}
                </p>
                <ul style={{ margin: 0, paddingLeft: "1.2rem" }}>
                  {ins.recommended_actions.map((a, i) => (
                    <li key={i}>{a}</li>
                  ))}
                </ul>
              </div>
            ))
          )}
        </div>
      )}
    </div>
  );
}
