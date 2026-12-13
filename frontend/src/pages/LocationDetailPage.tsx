import { orderTimelinePath } from "../features/orders/orderPaths";
import { useEffect, useState } from "react";
import { useSelector } from "react-redux";
import { Link, useParams } from "react-router-dom";
import { hasPlannerAccess, selectRole } from "../features/auth/authSlice";
import {
  useGetLocationQuery,
  useGetSkusQuery,
  useUpdateLocationMutation,
} from "../features/catalog/catalogApi";
import { useGetExceptionsQuery } from "../features/exceptions/exceptionsApi";
import { useGetInventoryQuery, useGetReceiptsQuery } from "../features/supply/supplyApi";
import { FormField } from "../components/FormField";
import { ViewState } from "../components/ViewState";
import { parseApiError } from "../utils/errors";
import { formatDateTime } from "../utils/format";

export function LocationDetailPage() {
  const { id } = useParams<{ id: string }>();
  const locId = Number(id);
  const role = useSelector(selectRole);
  const locQuery = useGetLocationQuery(locId, { skip: !Number.isFinite(locId) });
  const skusQuery = useGetSkusQuery();
  const invQuery = useGetInventoryQuery({ location_id: locId }, { skip: !Number.isFinite(locId) });
  const recQuery = useGetReceiptsQuery({}, { skip: !Number.isFinite(locId) });
  const excQuery = useGetExceptionsQuery({ status: "open", page: 1, page_size: 100 });
  const [tab, setTab] = useState<"inventory" | "receipts" | "exceptions">("inventory");
  const [updateLocation, { isLoading: isSaving }] = useUpdateLocationMutation();

  const [name, setName] = useState("");
  const [timezone, setTimezone] = useState("");
  const [formError, setFormError] = useState<string | null>(null);
  const [savedMsg, setSavedMsg] = useState<string | null>(null);

  useEffect(() => {
    if (locQuery.data) {
      setName(locQuery.data.name);
      setTimezone(locQuery.data.timezone);
    }
  }, [locQuery.data]);

  async function handleSave(e: React.FormEvent) {
    e.preventDefault();
    if (!locQuery.data) return;
    setFormError(null);
    setSavedMsg(null);
    if (!name.trim() || !timezone.trim()) {
      setFormError("Name and timezone are required.");
      return;
    }
    try {
      await updateLocation({
        id: locQuery.data.id,
        version: locQuery.data.version,
        name: name.trim(),
        timezone: timezone.trim(),
      }).unwrap();
      setSavedMsg("Location updated.");
    } catch (err) {
      const parsed = parseApiError(err);
      if (parsed.status === 409) {
        locQuery.refetch();
        setFormError("This record changed — review the latest version.");
      } else {
        setFormError(parsed.message);
      }
    }
  }

  const skus = skusQuery.data ?? [];
  const invRows = invQuery.data ?? [];
  const recRows = (recQuery.data ?? []).filter((r) => r.location_id === locId);
  const excRows = (excQuery.data ?? []).filter((e) => {
    const s = skus.find((x) => x.sku_code === e.sku_code);
    return s ? invRows.some((i) => i.sku_id === s.id) : false;
  });
  const stockedCount = invRows.filter((i) => i.on_hand_qty > 0).length;
  const activeRecCount = recRows.filter(
    (r) => r.status === "PLANNED" || r.status === "IN_TRANSIT",
  ).length;
  const skuLabel = (id: number) => {
    const s = skus.find((x) => x.id === id);
    return s ? `${s.name} (${s.sku_code})` : `SKU #${id}`;
  };

  const viewState = locQuery.isLoading
    ? ({ status: "loading" } as const)
    : locQuery.isError
      ? ({
          status: "error",
          message: parseApiError(locQuery.error).message,
          onRetry: locQuery.refetch,
        } as const)
      : !locQuery.data
        ? ({ status: "empty", title: "Location not found." } as const)
        : ({
            status: "ready",
            children: (
              <div>
                <div
                  style={{
                    display: "grid",
                    gridTemplateColumns: "repeat(auto-fit, minmax(150px, 1fr))",
                    gap: "0.75rem",
                    margin: "1rem 0",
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
                    <strong style={{ fontSize: "1.35rem" }}>{stockedCount}</strong>
                    <div style={{ fontSize: "0.82rem", color: "var(--text-secondary)" }}>
                      Stocked SKUs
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
                    <strong style={{ fontSize: "1.35rem" }}>{activeRecCount}</strong>
                    <div style={{ fontSize: "0.82rem", color: "var(--text-secondary)" }}>
                      Active receipts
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
                  <button
                    type="button"
                    onClick={() => setTab("inventory")}
                    style={{
                      background:
                        tab === "inventory" ? "var(--accent-primary)" : "var(--bg-surface)",
                      color: tab === "inventory" ? "#ffffff" : "var(--text-primary)",
                      border: "1px solid var(--border-default)",
                      borderRadius: 8,
                      padding: "0.45rem 0.9rem",
                    }}
                  >
                    Inventory ({invRows.length})
                  </button>
                  <button
                    type="button"
                    onClick={() => setTab("receipts")}
                    style={{
                      background:
                        tab === "receipts" ? "var(--accent-primary)" : "var(--bg-surface)",
                      color: tab === "receipts" ? "#ffffff" : "var(--text-primary)",
                      border: "1px solid var(--border-default)",
                      borderRadius: 8,
                      padding: "0.45rem 0.9rem",
                    }}
                  >
                    Inbound Receipts ({recRows.length})
                  </button>
                  <button
                    type="button"
                    onClick={() => setTab("exceptions")}
                    style={{
                      background:
                        tab === "exceptions" ? "var(--accent-primary)" : "var(--bg-surface)",
                      color: tab === "exceptions" ? "#ffffff" : "var(--text-primary)",
                      border: "1px solid var(--border-default)",
                      borderRadius: 8,
                      padding: "0.45rem 0.9rem",
                    }}
                  >
                    Exceptions ({excRows.length})
                  </button>
                </div>

                {tab === "inventory" && (
                  <div
                    style={{
                      background: "var(--bg-surface)",
                      border: "1px solid var(--border-default)",
                      borderRadius: 8,
                      padding: "0.9rem",
                    }}
                  >
                    {invRows.length === 0 ? (
                      <p style={{ margin: 0, color: "var(--text-secondary)" }}>
                        No inventory at this warehouse.
                      </p>
                    ) : (
                      <table style={{ width: "100%", borderCollapse: "collapse" }}>
                        <thead>
                          <tr>
                            <th style={{ textAlign: "left", padding: "0.4rem" }}>Product</th>
                            <th style={{ textAlign: "right", padding: "0.4rem" }}>On-hand</th>
                            <th style={{ textAlign: "left", padding: "0.4rem" }}>Updated</th>
                          </tr>
                        </thead>
                        <tbody>
                          {invRows.map((r) => (
                            <tr key={r.id} style={{ borderTop: "1px solid var(--border-default)" }}>
                              <td style={{ padding: "0.4rem" }}>
                                <Link to={`/skus/${r.sku_id}`}>{skuLabel(r.sku_id)}</Link>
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
                    }}
                  >
                    {recRows.length === 0 ? (
                      <p style={{ margin: 0, color: "var(--text-secondary)" }}>
                        No receipts for this warehouse.
                      </p>
                    ) : (
                      <table style={{ width: "100%", borderCollapse: "collapse" }}>
                        <thead>
                          <tr>
                            <th style={{ textAlign: "left", padding: "0.4rem" }}>Receipt</th>
                            <th style={{ textAlign: "left", padding: "0.4rem" }}>Product</th>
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
                              <td style={{ padding: "0.4rem" }}>{skuLabel(r.sku_id)}</td>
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

                {tab === "exceptions" && (
                  <div
                    style={{
                      background: "var(--bg-surface)",
                      border: "1px solid var(--border-default)",
                      borderRadius: 8,
                      padding: "0.9rem",
                    }}
                  >
                    {excRows.length === 0 ? (
                      <p style={{ margin: 0, color: "var(--text-secondary)" }}>
                        No open exceptions at this warehouse.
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

                <p>
                  <strong>Code:</strong> {locQuery.data.code} | <strong>Version:</strong>{" "}
                  {locQuery.data.version}
                </p>
                {hasPlannerAccess(role) && (
                  <form
                    onSubmit={handleSave}
                    style={{ display: "grid", gap: "0.75rem", maxWidth: 420 }}
                  >
                    <FormField label="Name" id="edit-loc-name">
                      <input
                        id="edit-loc-name"
                        value={name}
                        onChange={(e) => setName(e.target.value)}
                      />
                    </FormField>
                    <FormField label="Timezone" id="edit-loc-tz">
                      <input
                        id="edit-loc-tz"
                        value={timezone}
                        onChange={(e) => setTimezone(e.target.value)}
                      />
                    </FormField>
                    {formError && <p role="alert">{formError}</p>}
                    {savedMsg && <p role="status">{savedMsg}</p>}
                    <button type="submit" disabled={isSaving}>
                      {isSaving ? "Saving..." : "Save Location"}
                    </button>
                  </form>
                )}
              </div>
            ),
          } as const);

  return (
    <section>
      <p>
        <Link to="/locations">← Back to Locations</Link>
      </p>
      <h1>Location Detail</h1>
      <ViewState state={viewState} />
    </section>
  );
}
