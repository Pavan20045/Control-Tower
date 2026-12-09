import { useEffect, useState } from "react";
import { useSelector } from "react-redux";
import { Link, useParams } from "react-router-dom";
import { selectRole } from "../features/auth/authSlice";
import { useGetSkuQuery, useUpdateSkuMutation } from "../features/catalog/catalogApi";
import { SkuTimelinePanel } from "../features/orders/SkuTimelinePanel";
import { FormField } from "../components/FormField";
import { ViewState } from "../components/ViewState";
import { parseApiError } from "../utils/errors";

export function SkuDetailPage() {
  const { id } = useParams<{ id: string }>();
  const skuId = Number(id);
  const role = useSelector(selectRole);
  const skuQuery = useGetSkuQuery(skuId, { skip: !Number.isFinite(skuId) });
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
                {role === "planner" && (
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
                <SkuTimelinePanel skuId={skuQuery.data.id} locationIds={[]} />
              </div>
            ),
          } as const);

  return (
    <section>
      <p>
        <Link to="/skus">← Back to SKUs</Link>
      </p>
      <h1>SKU Detail</h1>
      <ViewState state={viewState} />
    </section>
  );
}
