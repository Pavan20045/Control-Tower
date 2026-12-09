import { useEffect, useState } from "react";
import { useSelector } from "react-redux";
import { Link, useParams } from "react-router-dom";
import { selectRole } from "../features/auth/authSlice";
import { useGetLocationQuery, useUpdateLocationMutation } from "../features/catalog/catalogApi";
import { FormField } from "../components/FormField";
import { ViewState } from "../components/ViewState";
import { parseApiError } from "../utils/errors";

export function LocationDetailPage() {
  const { id } = useParams<{ id: string }>();
  const locId = Number(id);
  const role = useSelector(selectRole);
  const locQuery = useGetLocationQuery(locId, { skip: !Number.isFinite(locId) });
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
                <p>
                  <strong>Code:</strong> {locQuery.data.code} | <strong>Version:</strong>{" "}
                  {locQuery.data.version}
                </p>
                {role === "planner" && (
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
