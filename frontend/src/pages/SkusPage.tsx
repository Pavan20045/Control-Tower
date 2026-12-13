import { useState } from "react";
import { useSelector } from "react-redux";
import { Link } from "react-router-dom";
import { hasPlannerAccess, selectRole } from "../features/auth/authSlice";
import {
  useCreateSkuMutation,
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
import styles from "./SkusPage.module.css";

export function SkusPage() {
  const role = useSelector(selectRole);
  const skusQuery = useGetSkusQuery();
  const locsQuery = useGetLocationsQuery();
  const invQuery = useGetInventoryQuery({});
  const recQuery = useGetReceiptsQuery({});
  const excQuery = useGetExceptionsQuery({ status: "open", page: 1, page_size: 100 });
  const [createSku, { isLoading: isCreating }] = useCreateSkuMutation();
  const [createOpen, setCreateOpen] = useState(false);
  const [search, setSearch] = useState("");
  const [warehouseId, setWarehouseId] = useState("");
  const [availFilter, setAvailFilter] = useState<"all" | "available" | "shortage">("all");
  const [page, setPage] = useState(1);

  const [skuCode, setSkuCode] = useState("");
  const [name, setName] = useState("");
  const [uom, setUom] = useState("");
  const [leadTime, setLeadTime] = useState("0");
  const [touched, setTouched] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);
  const [idempotencyKey, setIdempotencyKey] = useState(() => crypto.randomUUID());

  const codeError = touched && !skuCode.trim() ? "SKU code is required." : undefined;
  const nameError = touched && !name.trim() ? "Name is required." : undefined;
  const leadNum = Number(leadTime);
  const leadError =
    touched && (!Number.isInteger(leadNum) || leadNum < 0)
      ? "Lead time must be a non-negative integer."
      : undefined;

  async function handleCreate(e: React.FormEvent) {
    e.preventDefault();
    setTouched(true);
    setFormError(null);
    if (!skuCode.trim() || !name.trim() || !Number.isInteger(leadNum) || leadNum < 0) return;
    try {
      await createSku({
        sku_code: skuCode.trim(),
        name: name.trim(),
        uom: uom.trim() || undefined,
        lead_time_days: leadNum,
        idempotencyKey,
      }).unwrap();
      setSkuCode("");
      setName("");
      setUom("");
      setLeadTime("0");
      setTouched(false);
      setIdempotencyKey(crypto.randomUUID());
      setCreateOpen(false);
    } catch (err) {
      const parsed = parseApiError(err);
      if (parsed.status === 409) {
        setFormError("A SKU with this code already exists.");
      } else {
        setFormError(parsed.message);
      }
    }
  }

  const skus = skusQuery.data ?? [];
  const locs = locsQuery.data ?? [];
  const inventory = invQuery.data ?? [];
  const receipts = recQuery.data ?? [];
  const exceptions = excQuery.data ?? [];

  const withStockCount = skus.filter((s) =>
    inventory.some((i) => i.sku_id === s.id && i.on_hand_qty > 0),
  ).length;
  const backorderSkuCodes = new Set(
    exceptions.filter((e) => e.type === "BACKORDER").map((e) => e.sku_code),
  );
  const inboundSkuIds = new Set(
    receipts
      .filter((r) => r.status === "PLANNED" || r.status === "IN_TRANSIT")
      .map((r) => r.sku_id),
  );

  const enriched = skus.map((s) => {
    const locInv = inventory.filter(
      (i) => i.sku_id === s.id && (!warehouseId || i.location_id === Number(warehouseId)),
    );
    const onHand = locInv.reduce((sum, i) => sum + i.on_hand_qty, 0);
    const hasBo = backorderSkuCodes.has(s.sku_code);
    return { sku: s, onHand, hasBo };
  });

  const filtered = enriched.filter(({ sku, onHand, hasBo }) => {
    if (
      search.trim() &&
      !sku.name.toLowerCase().includes(search.toLowerCase()) &&
      !sku.sku_code.toLowerCase().includes(search.toLowerCase())
    ) {
      return false;
    }
    if (availFilter === "available" && (onHand <= 0 || hasBo)) return false;
    if (availFilter === "shortage" && !hasBo && onHand > 0) return false;
    return true;
  });

  const pageSize = 10;
  const totalPages = Math.max(1, Math.ceil(filtered.length / pageSize));
  const paged = filtered.slice((page - 1) * pageSize, page * pageSize);

  return (
    <section className={styles.page}>
      <div className={styles.hero}>
        <div>
          <div className={styles.eyebrow}>PRODUCT INTELLIGENCE</div>
          <h1 className={styles.title}>SKU Management</h1>
          <p className={styles.subtitle}>
            Manage product information, inventory availability and fulfillment risks.
          </p>
        </div>
        {hasPlannerAccess(role) && (
          <button type="button" className={styles.addBtn} onClick={() => setCreateOpen(true)}>
            + Add SKU
          </button>
        )}
      </div>

      <div className={styles.kpiGrid}>
        <div className={styles.kpiCard}>
          <div className={styles.kpiVal}>{skus.length}</div>
          <div className={styles.kpiLabel}>Total SKUs</div>
        </div>
        <div className={styles.kpiCard}>
          <div className={styles.kpiVal}>{withStockCount}</div>
          <div className={styles.kpiLabel}>SKUs with stock</div>
        </div>
        <div className={styles.kpiCard}>
          <div className={styles.kpiVal} style={{ color: "var(--color-danger)" }}>
            {backorderSkuCodes.size}
          </div>
          <div className={styles.kpiLabel}>SKUs with backorders</div>
        </div>
        <div className={styles.kpiCard}>
          <div className={styles.kpiVal}>{inboundSkuIds.size}</div>
          <div className={styles.kpiLabel}>SKUs with active inbound supply</div>
        </div>
      </div>

      {hasPlannerAccess(role) && (
        <Dialog open={createOpen} onClose={() => setCreateOpen(false)} title="Create SKU">
          <form onSubmit={handleCreate} style={{ display: "grid", gap: "0.75rem" }}>
            <FormField label="SKU Code" id="sku-code" error={codeError}>
              <input
                id="sku-code"
                value={skuCode}
                onChange={(e) => {
                  setSkuCode(e.target.value);
                  setIdempotencyKey(crypto.randomUUID());
                }}
                onBlur={() => setTouched(true)}
              />
            </FormField>
            <FormField label="Name" id="sku-name" error={nameError}>
              <input
                id="sku-name"
                value={name}
                onChange={(e) => {
                  setName(e.target.value);
                  setIdempotencyKey(crypto.randomUUID());
                }}
                onBlur={() => setTouched(true)}
              />
            </FormField>
            <FormField label="Unit of Measure (optional)" id="sku-uom">
              <input
                id="sku-uom"
                value={uom}
                placeholder="e.g. each, box, kg"
                onChange={(e) => {
                  setUom(e.target.value);
                  setIdempotencyKey(crypto.randomUUID());
                }}
              />
            </FormField>
            <FormField label="Lead Time (days)" id="sku-lead" error={leadError}>
              <input
                id="sku-lead"
                type="number"
                min={0}
                value={leadTime}
                onChange={(e) => {
                  setLeadTime(e.target.value);
                  setIdempotencyKey(crypto.randomUUID());
                }}
                onBlur={() => setTouched(true)}
              />
            </FormField>
            {formError && <p role="alert">{formError}</p>}
            <div style={{ display: "flex", gap: "0.5rem", justifyContent: "flex-end" }}>
              <button
                type="button"
                onClick={() => {
                  setSkuCode("");
                  setName("");
                  setUom("");
                  setLeadTime("0");
                  setTouched(false);
                  setFormError(null);
                  setCreateOpen(false);
                }}
              >
                Cancel
              </button>
              <button type="submit" disabled={isCreating}>
                {isCreating ? "Creating..." : "Create SKU"}
              </button>
            </div>
          </form>
        </Dialog>
      )}

      {skusQuery.isLoading && <ViewState state={{ status: "loading" }} />}
      {skusQuery.isError && (
        <ViewState
          state={{
            status: "error",
            message: parseApiError(skusQuery.error).message,
            onRetry: skusQuery.refetch,
          }}
        />
      )}
      {!skusQuery.isLoading && !skusQuery.isError && skus.length === 0 && (
        <ViewState state={{ status: "empty", title: "No SKUs found." }} />
      )}

      {!skusQuery.isLoading && !skusQuery.isError && skus.length > 0 && (
        <div className={styles.card}>
          <div className={styles.toolbar}>
            <input
              type="search"
              className={styles.searchInput}
              placeholder="Search product name or SKU..."
              value={search}
              onChange={(e) => {
                setSearch(e.target.value);
                setPage(1);
              }}
            />
            <Select
              aria-label="Availability filter"
              value={availFilter}
              onChange={(val) => {
                setAvailFilter(val as "all" | "available" | "shortage");
                setPage(1);
              }}
              options={[
                { value: "all", label: "All availability" },
                { value: "available", label: "Available" },
                { value: "shortage", label: "Shortage" },
              ]}
            />
            <Select
              aria-label="Warehouse filter"
              value={warehouseId}
              onChange={(val) => {
                setWarehouseId(val);
                setPage(1);
              }}
              options={[
                { value: "", label: "All warehouses" },
                ...locs.map((l) => ({ value: String(l.id), label: `${l.name} (${l.code})` })),
              ]}
            />
          </div>
          <div style={{ overflowX: "auto" }}>
            <table style={{ width: "100%", borderCollapse: "collapse" }}>
              <thead>
                <tr>
                  <th style={{ textAlign: "left", padding: "0.5rem" }}>Product / SKU</th>
                  <th style={{ textAlign: "right", padding: "0.5rem" }}>Lead Time</th>
                  <th style={{ textAlign: "right", padding: "0.5rem" }}>On-hand</th>
                  <th style={{ textAlign: "left", padding: "0.5rem" }}>Status</th>
                  <th style={{ textAlign: "right", padding: "0.5rem" }}>Actions</th>
                </tr>
              </thead>
              <tbody>
                {paged.map(({ sku, onHand, hasBo }) => (
                  <tr key={sku.id} style={{ borderTop: "1px solid var(--border-default)" }}>
                    <td style={{ padding: "0.5rem" }}>
                      <Link to={`/skus/${sku.id}`} style={{ fontWeight: 600 }}>
                        {sku.name}
                      </Link>
                      <div style={{ fontSize: "0.8rem", color: "var(--text-secondary)" }}>
                        {sku.sku_code}
                      </div>
                    </td>
                    <td style={{ textAlign: "right", padding: "0.5rem" }}>{sku.lead_time_days}d</td>
                    <td style={{ textAlign: "right", padding: "0.5rem", fontWeight: 600 }}>
                      {onHand}
                    </td>
                    <td style={{ padding: "0.5rem" }}>
                      <span
                        className={`${styles.badge} ${
                          hasBo || onHand <= 0 ? styles.badgeWarn : styles.badgeOk
                        }`}
                      >
                        {hasBo || onHand <= 0 ? "Shortage" : "Available"}
                      </span>
                    </td>
                    <td style={{ textAlign: "right", padding: "0.5rem" }}>
                      <Link to={`/skus/${sku.id}`}>View Details</Link>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div
            style={{
              display: "flex",
              justifyContent: "space-between",
              alignItems: "center",
              marginTop: "0.85rem",
              fontSize: "0.85rem",
              color: "var(--text-secondary)",
            }}
          >
            <span>
              Page {page} of {totalPages} ({filtered.length} products)
            </span>
            <div style={{ display: "flex", gap: "0.5rem" }}>
              <button type="button" disabled={page <= 1} onClick={() => setPage((p) => p - 1)}>
                Prev
              </button>
              <button
                type="button"
                disabled={page >= totalPages}
                onClick={() => setPage((p) => p + 1)}
              >
                Next
              </button>
            </div>
          </div>
        </div>
      )}
    </section>
  );
}
