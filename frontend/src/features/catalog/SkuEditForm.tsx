import { useEffect, useState } from "react";
import { FormField } from "../../components/FormField";
import type { Sku } from "../../types/api";
import { parseApiError } from "../../utils/errors";
import { useUpdateSkuMutation } from "./catalogApi";

export function SkuEditForm({ sku, onConflict }: { sku: Sku; onConflict: () => void }) {
  const [updateSku, { isLoading: isSaving }] = useUpdateSkuMutation();

  const [name, setName] = useState("");
  const [leadTime, setLeadTime] = useState("0");
  const [formError, setFormError] = useState<string | null>(null);
  const [savedMsg, setSavedMsg] = useState<string | null>(null);

  useEffect(() => {
    setName(sku.name);
    setLeadTime(String(sku.lead_time_days));
  }, [sku]);

  async function handleSave(e: React.FormEvent) {
    e.preventDefault();
    setFormError(null);
    setSavedMsg(null);
    const leadNum = Number(leadTime);
    if (!name.trim() || !Number.isInteger(leadNum) || leadNum < 0) {
      setFormError("Provide a valid name and non-negative integer lead time.");
      return;
    }
    try {
      await updateSku({
        id: sku.id,
        version: sku.version,
        name: name.trim(),
        lead_time_days: leadNum,
      }).unwrap();
      setSavedMsg("SKU updated.");
    } catch (err) {
      const parsed = parseApiError(err);
      if (parsed.status === 409) {
        onConflict();
        setFormError("This record changed — review the latest version.");
      } else {
        setFormError(parsed.message);
      }
    }
  }

  return (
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
        <input id="edit-sku-name" value={name} onChange={(e) => setName(e.target.value)} />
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
  );
}
