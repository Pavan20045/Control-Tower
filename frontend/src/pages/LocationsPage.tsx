import { useState } from "react";
import { useSelector } from "react-redux";
import { Link } from "react-router-dom";
import { hasPlannerAccess, selectRole } from "../features/auth/authSlice";
import {
  useCreateLocationMutation,
  useGetLocationsQuery,
  useGetSkusQuery,
} from "../features/catalog/catalogApi";
import { useGetExceptionsQuery } from "../features/exceptions/exceptionsApi";
import { useGetInventoryQuery, useGetReceiptsQuery } from "../features/supply/supplyApi";
import { Dialog } from "../components/Dialog";
import { FormField } from "../components/FormField";
import { Select } from "../components/Select";
import { ViewState } from "../components/ViewState";
import { parseApiError } from "../utils/errors";
import { getTimezoneOptions } from "../utils/format";
import styles from "./LocationsPage.module.css";

export function LocationsPage() {
  const role = useSelector(selectRole);
  const locsQuery = useGetLocationsQuery();
  const skusQuery = useGetSkusQuery();
  const invQuery = useGetInventoryQuery({});
  const recQuery = useGetReceiptsQuery({});
  const excQuery = useGetExceptionsQuery({ status: "open", page: 1, page_size: 100 });
  const [createLocation, { isLoading: isCreating }] = useCreateLocationMutation();
  const [createOpen, setCreateOpen] = useState(false);
  const [invSearch, setInvSearch] = useState("");

  const [code, setCode] = useState("");
  const [name, setName] = useState("");
  const [timezone, setTimezone] = useState("Asia/Kolkata");
  const [touched, setTouched] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);
  const [idempotencyKey, setIdempotencyKey] = useState(() => crypto.randomUUID());

  const codeError = touched && !code.trim() ? "Location code is required." : undefined;
  const nameError = touched && !name.trim() ? "Name is required." : undefined;
  const tzError = touched && !timezone.trim() ? "Timezone is required." : undefined;

  async function handleCreate(e: React.FormEvent) {
    e.preventDefault();
    setTouched(true);
    setFormError(null);
    if (!code.trim() || !name.trim() || !timezone.trim()) return;
    try {
      await createLocation({
        code: code.trim(),
        name: name.trim(),
        timezone: timezone.trim(),
        idempotencyKey,
      }).unwrap();
      setCode("");
      setName("");
      setTouched(false);
      setIdempotencyKey(crypto.randomUUID());
      setCreateOpen(false);
    } catch (err) {
      const parsed = parseApiError(err);
      if (parsed.status === 409) {
        setFormError("A location with this code already exists.");
      } else {
        setFormError(parsed.message);
      }
    }
  }

  const locs = locsQuery.data ?? [];
  const skus = skusQuery.data ?? [];
  const inventory = invQuery.data ?? [];
  const receipts = recQuery.data ?? [];
  const openExceptions = excQuery.data ?? [];

  const distinctStockedSkus = new Set(
    inventory.filter((i) => i.on_hand_qty > 0).map((i) => i.sku_id),
  ).size;
  const activeReceipts = receipts.filter(
    (r) => r.status === "PLANNED" || r.status === "IN_TRANSIT",
  ).length;
  const riskLocs = new Set(
    openExceptions.flatMap((e) => {
      const s = skus.find((x) => x.sku_code === e.sku_code);
      if (!s) return [];
      return inventory
        .filter((i) => i.sku_id === s.id && i.on_hand_qty > 0)
        .map((i) => i.location_id);
    }),
  ).size;

  const filteredSkus = skus.filter(
    (s) =>
      !invSearch.trim() ||
      s.name.toLowerCase().includes(invSearch.toLowerCase()) ||
      s.sku_code.toLowerCase().includes(invSearch.toLowerCase()),
  );
  return (
    <section className={styles.page}>
      <div className={styles.hero}>
        <div>
          <div className={styles.eyebrow}>DISTRIBUTION NETWORK</div>
          <h1 className={styles.title}>Locations</h1>
          <p className={styles.subtitle}>
            Manage distribution centers and monitor warehouse-level inventory.
          </p>
        </div>
        {hasPlannerAccess(role) && (
          <button type="button" className={styles.addBtn} onClick={() => setCreateOpen(true)}>
            + Add Location
          </button>
        )}
      </div>

      <div className={styles.kpiGrid}>
        <div className={styles.kpiCard}>
          <div className={styles.kpiVal}>{locs.length}</div>
          <div className={styles.kpiLabel}>Total locations</div>
        </div>
        <div className={styles.kpiCard}>
          <div className={styles.kpiVal}>{distinctStockedSkus}</div>
          <div className={styles.kpiLabel}>Distinct stocked SKUs</div>
        </div>
        <div className={styles.kpiCard}>
          <div className={styles.kpiVal}>{activeReceipts}</div>
          <div className={styles.kpiLabel}>Active receipts</div>
        </div>
        <div className={styles.kpiCard}>
          <div className={styles.kpiVal} style={{ color: "var(--color-danger)" }}>
            {riskLocs}
          </div>
          <div className={styles.kpiLabel}>Locations with risks</div>
        </div>
      </div>

      {locs.length > 0 && (
        <div className={styles.dcGrid}>
          {locs.map((loc) => {
            const stockedCount = new Set(
              inventory
                .filter((i) => i.location_id === loc.id && i.on_hand_qty > 0)
                .map((i) => i.sku_id),
            ).size;
            const locReceipts = receipts.filter(
              (r) =>
                r.location_id === loc.id && (r.status === "PLANNED" || r.status === "IN_TRANSIT"),
            ).length;
            return (
              <div key={loc.id} className={styles.dcCard}>
                <div>
                  <div className={styles.dcName}>{loc.name}</div>
                  <div className={styles.dcMeta}>
                    Code: {loc.code} · {loc.timezone}
                  </div>
                </div>
                <div className={styles.dcStats}>
                  <div>
                    <strong style={{ fontSize: "1.2rem" }}>{stockedCount}</strong>
                    <div className={styles.dcMeta}>Stocked SKUs</div>
                  </div>
                  <div>
                    <strong style={{ fontSize: "1.2rem" }}>{locReceipts}</strong>
                    <div className={styles.dcMeta}>Inbound receipts</div>
                  </div>
                </div>
                <Link to={`/locations/${loc.id}`} className={styles.dcBtn}>
                  View Details
                </Link>
              </div>
            );
          })}
        </div>
      )}

      {skus.length > 0 && locs.length > 0 && (
        <div className={styles.card}>
          <div className={styles.cardHeader}>
            <h2 style={{ margin: 0, fontSize: "1.1rem" }}>Inventory across locations</h2>
            <input
              type="search"
              className={styles.searchInput}
              placeholder="Search product or SKU..."
              value={invSearch}
              onChange={(e) => setInvSearch(e.target.value)}
            />
          </div>
          <div style={{ overflowX: "auto" }}>
            <table style={{ width: "100%", borderCollapse: "collapse" }}>
              <thead>
                <tr>
                  <th style={{ textAlign: "left", padding: "0.5rem" }}>Product / SKU</th>
                  {locs.map((l) => (
                    <th key={l.id} style={{ textAlign: "right", padding: "0.5rem" }}>
                      {l.code}
                    </th>
                  ))}
                  <th style={{ textAlign: "right", padding: "0.5rem" }}>Total on-hand</th>
                </tr>
              </thead>
              <tbody>
                {filteredSkus.slice(0, 20).map((sku) => {
                  const total = locs.reduce((sum, l) => {
                    const row = inventory.find(
                      (i) => i.sku_id === sku.id && i.location_id === l.id,
                    );
                    return sum + (row?.on_hand_qty ?? 0);
                  }, 0);
                  return (
                    <tr key={sku.id} style={{ borderTop: "1px solid var(--border-default)" }}>
                      <td style={{ padding: "0.5rem" }}>
                        <Link to={`/skus/${sku.id}`} style={{ fontWeight: 600 }}>
                          {sku.name}
                        </Link>
                        <div style={{ fontSize: "0.8rem", color: "var(--text-secondary)" }}>
                          {sku.sku_code}
                        </div>
                      </td>
                      {locs.map((l) => {
                        const row = inventory.find(
                          (i) => i.sku_id === sku.id && i.location_id === l.id,
                        );
                        return (
                          <td key={l.id} style={{ textAlign: "right", padding: "0.5rem" }}>
                            {row?.on_hand_qty ?? 0}
                          </td>
                        );
                      })}
                      <td style={{ textAlign: "right", padding: "0.5rem", fontWeight: 700 }}>
                        {total}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </div>
      )}
      {hasPlannerAccess(role) && (
        <Dialog open={createOpen} onClose={() => setCreateOpen(false)} title="Create Location">
          <form onSubmit={handleCreate} style={{ display: "grid", gap: "0.75rem" }}>
            <FormField label="Code" id="loc-code" error={codeError}>
              <input
                id="loc-code"
                value={code}
                onChange={(e) => {
                  setCode(e.target.value);
                  setIdempotencyKey(crypto.randomUUID());
                }}
                onBlur={() => setTouched(true)}
              />
            </FormField>
            <FormField label="Name" id="loc-name" error={nameError}>
              <input
                id="loc-name"
                value={name}
                onChange={(e) => {
                  setName(e.target.value);
                  setIdempotencyKey(crypto.randomUUID());
                }}
                onBlur={() => setTouched(true)}
              />
            </FormField>
            <FormField label="Timezone" id="loc-tz" error={tzError}>
              <Select
                id="loc-tz"
                searchable
                value={timezone}
                options={getTimezoneOptions()}
                onChange={(val) => {
                  setTimezone(val);
                  setIdempotencyKey(crypto.randomUUID());
                }}
              />
            </FormField>
            {formError && <p role="alert">{formError}</p>}
            <button type="submit" disabled={isCreating}>
              {isCreating ? "Creating..." : "Create Location"}
            </button>
          </form>
        </Dialog>
      )}
      {locsQuery.isLoading && <ViewState state={{ status: "loading" }} />}
      {locsQuery.isError && (
        <ViewState
          state={{
            status: "error",
            message: parseApiError(locsQuery.error).message,
            onRetry: locsQuery.refetch,
          }}
        />
      )}
      {!locsQuery.isLoading && !locsQuery.isError && locs.length === 0 && (
        <ViewState state={{ status: "empty", title: "No locations found." }} />
      )}
    </section>
  );
}
