import { orderTimelinePath } from "../features/orders/orderPaths";
import { useReviewerSignIn } from "../features/auth/ReviewerAccess";
import { useEffect, useState } from "react";
import { useSelector } from "react-redux";
import { Link, useParams } from "react-router-dom";
import { hasPlannerAccess, selectRole } from "../features/auth/authSlice";
import { useGenerateShortageInsightsMutation } from "../features/ai/aiApi";
import {
  useGetLocationsQuery,
  useGetSkuQuery,
  useUpdateSkuMutation,
} from "../features/catalog/catalogApi";
import { useGetExceptionsQuery } from "../features/exceptions/exceptionsApi";
import { useGetInventoryQuery, useGetReceiptsQuery } from "../features/supply/supplyApi";
import { SkuTimelinePanel } from "../features/orders/SkuTimelinePanel";
import { FormField } from "../components/FormField";
import { ViewState } from "../components/ViewState";
import { parseApiError } from "../utils/errors";
import { formatDateTime } from "../utils/format";

export function SkuDetailPage() {
  const { id } = useParams<{ id: string }>();
  const skuId = Number(id);
  const role = useSelector(selectRole);
  const signIn = useReviewerSignIn();
  const skuQuery = useGetSkuQuery(skuId, { skip: !Number.isFinite(skuId) });
  const [
    generateInsights,
    {
      data: insightsData,
      isLoading: loadingInsights,
      isError: insightsError,
      error: insightsErrObj,
    },
  ] = useGenerateShortageInsightsMutation();
  const locsQuery = useGetLocationsQuery();
  const invQuery = useGetInventoryQuery({ sku_id: skuId }, { skip: !Number.isFinite(skuId) });
  const recQuery = useGetReceiptsQuery({ sku_id: skuId }, { skip: !Number.isFinite(skuId) });
  const excQuery = useGetExceptionsQuery({ status: "open", page: 1, page_size: 100 });
  const [tab, setTab] = useState<"inventory" | "receipts" | "timeline" | "exceptions">("inventory");
  const [updateSku, { isLoading: isSaving }] = useUpdateSkuMutation();

  const [name, setName] = useState("");
  const [leadTime, setLeadTime] = useState("0");
  const [formError, setFormError] = useState<string | null>(null);
  const [savedMsg, setSavedMsg] = useState<string | null>(null);

  useEffect(() => {
    if (skuQuery.data) {
      setName(skuQuery.data.name);
      setLeadTime(String(skuQuery.data.lead_time_days));
    }
  }, [skuQuery.data]);

  async function handleSave(e: React.FormEvent) {
    e.preventDefault();
    if (!skuQuery.data) return;
    setFormError(null);
    setSavedMsg(null);
    const leadNum = Number(leadTime);
    if (!name.trim() || !Number.isInteger(leadNum) || leadNum < 0) {
      setFormError("Provide a valid name and non-negative integer lead time.");
      return;
    }
    try {
      await updateSku({
        id: skuQuery.data.id,
        version: skuQuery.data.version,
        name: name.trim(),
        lead_time_days: leadNum,
      }).unwrap();
      setSavedMsg("SKU updated.");
    } catch (err) {
      const parsed = parseApiError(err);
      if (parsed.status === 409) {
        skuQuery.refetch();
        setFormError("This record changed — review the latest version.");
      } else {
        setFormError(parsed.message);
      }
    }
  }

  const locs = locsQuery.data ?? [];
  const invRows = invQuery.data ?? [];
  const recRows = recQuery.data ?? [];
  const excRows = (excQuery.data ?? []).filter((e) => e.sku_code === skuQuery.data?.sku_code);
  const totalOnHand = invRows.reduce((sum, r) => sum + r.on_hand_qty, 0);
  const locName = (id: number) => {
    const l = locs.find((x) => x.id === id);
    return l ? `${l.name} (${l.code})` : `Location #${id}`;
  };

  const viewState = skuQuery.isLoading
    ? ({ status: "loading" } as const)
    : skuQuery.isError
      ? ({
          status: "error",
          message: parseApiError(skuQuery.error).message,
          onRetry: skuQuery.refetch,
        } as const)
      : !skuQuery.data
        ? ({ status: "empty", title: "SKU not found." } as const)
        : ({
            status: "ready",
            children: (
              <div>
                <p>
                  <strong>Code:</strong> {skuQuery.data.sku_code} | <strong>Version:</strong>{" "}
                  {skuQuery.data.version}
                </p>
                {hasPlannerAccess(role) && (
                  <form
                    onSubmit={handleSave}
                    style={{
                      marginBottom: "1.5rem",
                      display: "grid",
                      gap: "0.75rem",
                      maxWidth: 420,
                    }}
                  >
                    <FormField label="Name" id="edit-sku-name">
                      <input
                        id="edit-sku-name"
                        value={name}
                        onChange={(e) => setName(e.target.value)}
                      />
                    </FormField>
                    <FormField label="Lead Time (days)" id="edit-sku-lead">
                      <input
                        id="edit-sku-lead"
                        type="number"
                        min={0}
                        value={leadTime}
                        onChange={(e) => setLeadTime(e.target.value)}
                      />
                    </FormField>
                    {formError && <p role="alert">{formError}</p>}
                    {savedMsg && <p role="status">{savedMsg}</p>}
                    <button type="submit" disabled={isSaving}>
                      {isSaving ? "Saving..." : "Save SKU"}
                    </button>
                  </form>
                )}
                <div
                  style={{
                    background: "linear-gradient(135deg, #3e362e, #2f2822)",
                    color: "#ffffff",
                    padding: "1.25rem 1.5rem",
                    borderRadius: 12,
                    marginBottom: "1rem",
                  }}
                >
                  <h2 style={{ margin: 0 }}>{skuQuery.data.name}</h2>
                  <div style={{ fontSize: "0.88rem", color: "#d6ccc2", marginTop: "0.25rem" }}>
                    {skuQuery.data.sku_code} · Lead time: {skuQuery.data.lead_time_days} days
                  </div>
                </div>

                <div
                  style={{
                    display: "grid",
                    gridTemplateColumns: "repeat(auto-fit, minmax(150px, 1fr))",
                    gap: "0.75rem",
                    marginBottom: "1rem",
                  }}
                >
                  <div
                    style={{
                      padding: "0.85rem",
                      border: "1px solid var(--border-default)",
                      borderRadius: 8,
                      background: "var(--bg-surface)",
                    }}
                  >
                    <strong style={{ fontSize: "1.35rem" }}>{totalOnHand}</strong>
                    <div style={{ fontSize: "0.82rem", color: "var(--text-secondary)" }}>
                      Physical stock
                    </div>
                  </div>
                  <div
                    style={{
                      padding: "0.85rem",
                      border: "1px solid var(--border-default)",
                      borderRadius: 8,
                      background: "var(--bg-surface)",
                    }}
                  >
                    <strong style={{ fontSize: "1.35rem" }}>{recRows.length}</strong>
                    <div style={{ fontSize: "0.82rem", color: "var(--text-secondary)" }}>
                      Inbound receipts
                    </div>
                  </div>
                  <div
                    style={{
                      padding: "0.85rem",
                      border: "1px solid var(--border-default)",
                      borderRadius: 8,
                      background: "var(--bg-surface)",
                    }}
                  >
                    <strong style={{ fontSize: "1.35rem", color: "var(--color-danger)" }}>
                      {excRows.length}
                    </strong>
                    <div style={{ fontSize: "0.82rem", color: "var(--text-secondary)" }}>
                      Exceptions
                    </div>
                  </div>
                </div>

                <div
                  style={{
                    display: "flex",
                    gap: "0.5rem",
                    marginBottom: "0.85rem",
                    flexWrap: "wrap",
                  }}
                >
                  {(
                    [
                      ["inventory", `Inventory (${invRows.length})`],
                      ["receipts", `Inbound Receipts (${recRows.length})`],
                      ["timeline", "ATP Timeline"],
                      ["exceptions", `Exceptions (${excRows.length})`],
                    ] as const
                  ).map(([key, label]) => (
                    <button
                      key={key}
                      type="button"
                      onClick={() => setTab(key)}
                      style={{
                        background: tab === key ? "var(--accent-primary)" : "var(--bg-surface)",
                        color: tab === key ? "#ffffff" : "var(--text-primary)",
                        border: "1px solid var(--border-default)",
                        borderRadius: 8,
                        padding: "0.45rem 0.9rem",
                      }}
                    >
                      {label}
                    </button>
                  ))}
                </div>

                {tab === "inventory" && (
                  <div
                    style={{
                      background: "var(--bg-surface)",
                      border: "1px solid var(--border-default)",
                      borderRadius: 8,
                      padding: "0.9rem",
                      marginBottom: "1rem",
                    }}
                  >
                    {invRows.length === 0 ? (
                      <p style={{ margin: 0, color: "var(--text-secondary)" }}>
                        No inventory for this SKU.
                      </p>
                    ) : (
                      <table style={{ width: "100%", borderCollapse: "collapse" }}>
                        <thead>
                          <tr>
                            <th style={{ textAlign: "left", padding: "0.4rem" }}>Warehouse</th>
                            <th style={{ textAlign: "right", padding: "0.4rem" }}>On-hand</th>
                            <th style={{ textAlign: "left", padding: "0.4rem" }}>Updated</th>
                          </tr>
                        </thead>
                        <tbody>
                          {invRows.map((r) => (
                            <tr key={r.id} style={{ borderTop: "1px solid var(--border-default)" }}>
                              <td style={{ padding: "0.4rem" }}>
                                <Link to={`/locations/${r.location_id}`}>
                                  {locName(r.location_id)}
                                </Link>
                              </td>
                              <td
                                style={{ textAlign: "right", padding: "0.4rem", fontWeight: 600 }}
                              >
                                {r.on_hand_qty}
                              </td>
                              <td style={{ padding: "0.4rem" }}>{formatDateTime(r.updated_at)}</td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    )}
                  </div>
                )}

                {tab === "receipts" && (
                  <div
                    style={{
                      background: "var(--bg-surface)",
                      border: "1px solid var(--border-default)",
                      borderRadius: 8,
                      padding: "0.9rem",
                      marginBottom: "1rem",
                    }}
                  >
                    {recRows.length === 0 ? (
                      <p style={{ margin: 0, color: "var(--text-secondary)" }}>
                        No receipts for this SKU.
                      </p>
                    ) : (
                      <table style={{ width: "100%", borderCollapse: "collapse" }}>
                        <thead>
                          <tr>
                            <th style={{ textAlign: "left", padding: "0.4rem" }}>Receipt</th>
                            <th style={{ textAlign: "left", padding: "0.4rem" }}>Warehouse</th>
                            <th style={{ textAlign: "right", padding: "0.4rem" }}>Qty</th>
                            <th style={{ textAlign: "left", padding: "0.4rem" }}>ETA</th>
                            <th style={{ textAlign: "left", padding: "0.4rem" }}>Status</th>
                          </tr>
                        </thead>
                        <tbody>
                          {recRows.map((r) => (
                            <tr key={r.id} style={{ borderTop: "1px solid var(--border-default)" }}>
                              <td style={{ padding: "0.4rem" }}>
                                <Link
                                  to={`/supply?tab=receipts&receipt=${encodeURIComponent(r.receipt_code)}`}
                                >
                                  {r.receipt_code}
                                </Link>
                              </td>
                              <td style={{ padding: "0.4rem" }}>{locName(r.location_id)}</td>
                              <td style={{ textAlign: "right", padding: "0.4rem" }}>
                                {r.quantity}
                              </td>
                              <td style={{ padding: "0.4rem" }}>
                                {formatDateTime(r.expected_arrival_time)}
                              </td>
                              <td style={{ padding: "0.4rem" }}>{r.status}</td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    )}
                  </div>
                )}

                {tab === "timeline" && (
                  <SkuTimelinePanel
                    skuId={skuQuery.data.id}
                    skuLabel={`${skuQuery.data.name} (${skuQuery.data.sku_code})`}
                    locationIds={[]}
                  />
                )}

                {tab === "exceptions" && (
                  <div
                    style={{
                      background: "var(--bg-surface)",
                      border: "1px solid var(--border-default)",
                      borderRadius: 8,
                      padding: "0.9rem",
                      marginBottom: "1rem",
                    }}
                  >
                    {excRows.length === 0 ? (
                      <p style={{ margin: 0, color: "var(--text-secondary)" }}>
                        No open exceptions for this SKU.
                      </p>
                    ) : (
                      <table style={{ width: "100%", borderCollapse: "collapse" }}>
                        <thead>
                          <tr>
                            <th style={{ textAlign: "left", padding: "0.4rem" }}>Order</th>
                            <th style={{ textAlign: "left", padding: "0.4rem" }}>Type</th>
                            <th style={{ textAlign: "left", padding: "0.4rem" }}>Severity</th>
                            <th style={{ textAlign: "left", padding: "0.4rem" }}>Message</th>
                          </tr>
                        </thead>
                        <tbody>
                          {excRows.map((e) => (
                            <tr key={e.id} style={{ borderTop: "1px solid var(--border-default)" }}>
                              <td style={{ padding: "0.4rem" }}>
                                <Link to={orderTimelinePath(e.order_number, e.order_id)}>
                                  {e.order_number ?? `Order #${e.order_id}`}
                                </Link>
                              </td>
                              <td style={{ padding: "0.4rem" }}>{e.type}</td>
                              <td style={{ padding: "0.4rem" }}>{e.severity}</td>
                              <td style={{ padding: "0.4rem" }}>{e.message}</td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    )}
                  </div>
                )}
              </div>
            ),
          } as const);

  return (
    <section>
      <p>
        <Link to="/skus">← Back to SKUs</Link>
      </p>
      <h1>SKU Detail</h1>
      <div style={{ marginBottom: "1rem" }}>
        <button
          type="button"
          disabled={loadingInsights || !Number.isFinite(skuId)}
          onClick={role === "guest" ? signIn : () => generateInsights(skuId)}
        >
          {loadingInsights ? "Analyzing..." : "Generate Shortage Insights"}
        </button>
        {loadingInsights && (
          <p style={{ color: "var(--text-muted)", marginTop: "0.5rem" }}>
            Analyzing SKU shortage...
          </p>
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
                    Orders: {ins.affected_orders.join(", ") || "—"} | Causes:{" "}
                    {ins.causes.join(", ")}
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
      <ViewState state={viewState} />
    </section>
  );
}
