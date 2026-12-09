import { useState } from "react";
import { useSelector } from "react-redux";
import { Link } from "react-router-dom";
import { selectRole } from "../features/auth/authSlice";
import { useCreateSkuMutation, useGetSkusQuery } from "../features/catalog/catalogApi";
import { DataTable, type Column } from "../components/DataTable";
import { FormField } from "../components/FormField";
import { ViewState } from "../components/ViewState";
import type { Sku } from "../types/api";
import { parseApiError } from "../utils/errors";

export function SkusPage() {
  const role = useSelector(selectRole);
  const skusQuery = useGetSkusQuery();
  const [createSku, { isLoading: isCreating }] = useCreateSkuMutation();

  const [skuCode, setSkuCode] = useState("");
  const [name, setName] = useState("");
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
        lead_time_days: leadNum,
        idempotencyKey,
      }).unwrap();
      setSkuCode("");
      setName("");
      setLeadTime("0");
      setTouched(false);
      setIdempotencyKey(crypto.randomUUID());
    } catch (err) {
      const parsed = parseApiError(err);
      if (parsed.status === 409) {
        setFormError("A SKU with this code already exists.");
      } else {
        setFormError(parsed.message);
      }
    }
  }

  const columns: Column<Sku>[] = [
    {
      key: "sku_code",
      header: "SKU Code",
      render: (s) => <Link to={`/skus/${s.id}`}>{s.sku_code}</Link>,
    },
    { key: "name", header: "Name", render: (s) => s.name },
    { key: "lead_time_days", header: "Lead Time (days)", render: (s) => String(s.lead_time_days) },
    { key: "version", header: "Version", render: (s) => String(s.version) },
  ];

  const skus = skusQuery.data ?? [];
  const viewState = skusQuery.isLoading
    ? ({ status: "loading" } as const)
    : skusQuery.isError
      ? ({
          status: "error",
          message: parseApiError(skusQuery.error).message,
          onRetry: skusQuery.refetch,
        } as const)
      : skus.length === 0
        ? ({ status: "empty", title: "No SKUs found." } as const)
        : ({
            status: "ready",
            children: <DataTable<Sku> columns={columns} rows={skus} getRowKey={(s) => s.id} />,
          } as const);

  return (
    <section>
      <h1>SKUs</h1>
      {role === "planner" && (
        <form
          onSubmit={handleCreate}
          style={{ marginBottom: "1.5rem", display: "grid", gap: "0.75rem", maxWidth: 480 }}
        >
          <h2>Create SKU</h2>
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
          <button type="submit" disabled={isCreating}>
            {isCreating ? "Creating..." : "Create SKU"}
          </button>
        </form>
      )}
      <ViewState state={viewState} />
    </section>
  );
}
