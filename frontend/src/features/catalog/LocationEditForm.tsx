import { useEffect, useState } from "react";
import { FormField } from "../../components/FormField";
import type { Location } from "../../types/api";
import { parseApiError } from "../../utils/errors";
import { useUpdateLocationMutation } from "./catalogApi";

export function LocationEditForm({
  location,
  onConflict,
}: {
  location: Location;
  onConflict: () => void;
}) {
  const [updateLocation, { isLoading: isSaving }] = useUpdateLocationMutation();

  const [name, setName] = useState("");
  const [timezone, setTimezone] = useState("");
  const [formError, setFormError] = useState<string | null>(null);
  const [savedMsg, setSavedMsg] = useState<string | null>(null);

  useEffect(() => {
    setName(location.name);
    setTimezone(location.timezone);
  }, [location]);

  async function handleSave(e: React.FormEvent) {
    e.preventDefault();
    setFormError(null);
    setSavedMsg(null);
    if (!name.trim() || !timezone.trim()) {
      setFormError("Name and timezone are required.");
      return;
    }
    try {
      await updateLocation({
        id: location.id,
        version: location.version,
        name: name.trim(),
        timezone: timezone.trim(),
      }).unwrap();
      setSavedMsg("Location updated.");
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
    <form onSubmit={handleSave} style={{ display: "grid", gap: "0.75rem", maxWidth: 420 }}>
      <FormField label="Name" id="edit-loc-name">
        <input id="edit-loc-name" value={name} onChange={(e) => setName(e.target.value)} />
      </FormField>
      <FormField label="Timezone" id="edit-loc-tz">
        <input id="edit-loc-tz" value={timezone} onChange={(e) => setTimezone(e.target.value)} />
      </FormField>
      {formError && <p role="alert">{formError}</p>}
      {savedMsg && <p role="status">{savedMsg}</p>}
      <button type="submit" disabled={isSaving}>
        {isSaving ? "Saving..." : "Save Location"}
      </button>
    </form>
  );
}
