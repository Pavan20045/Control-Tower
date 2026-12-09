import { useState } from "react";
import { useSelector } from "react-redux";
import { Link } from "react-router-dom";
import { selectRole } from "../features/auth/authSlice";
import {
  useCreateLocationMutation,
  useGetLocationsQuery,
} from "../features/catalog/catalogApi";
import { DataTable, type Column } from "../components/DataTable";
import { FormField } from "../components/FormField";
import { ViewState } from "../components/ViewState";
import type { Location } from "../types/api";
import { parseApiError } from "../utils/errors";

export function LocationsPage() {
  const role = useSelector(selectRole);
  const locsQuery = useGetLocationsQuery();
  const [createLocation, { isLoading: isCreating }] = useCreateLocationMutation();

  const [code, setCode] = useState("");
  const [name, setName] = useState("");
  const [timezone, setTimezone] = useState("America/New_York");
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
    } catch (err) {
      const parsed = parseApiError(err);
      if (parsed.status === 409) {
        setFormError("A location with this code already exists.");
      } else {
        setFormError(parsed.message);
      }
    }
  }

  const columns: Column<Location>[] = [
    {
      key: "code",
      header: "Code",
      render: (l) => <Link to={`/locations/${l.id}`}>{l.code}</Link>,
    },
    { key: "name", header: "Name", render: (l) => l.name },
    { key: "timezone", header: "Timezone", render: (l) => l.timezone },
    { key: "version", header: "Version", render: (l) => String(l.version) },
  ];

  const locs = locsQuery.data ?? [];
  const viewState = locsQuery.isLoading
    ? ({ status: "loading" } as const)
    : locsQuery.isError
      ? ({
          status: "error",
          message: parseApiError(locsQuery.error).message,
          onRetry: locsQuery.refetch,
        } as const)
      : locs.length === 0
        ? ({ status: "empty", title: "No locations found." } as const)
        : ({
            status: "ready",
            children: (
              <DataTable<Location> columns={columns} rows={locs} getRowKey={(l) => l.id} />
            ),
          } as const);

  return (
    <section>
      <h1>Locations</h1>
      {role === "planner" && (
        <form onSubmit={handleCreate} style={{ marginBottom: "1.5rem", display: "grid", gap: "0.75rem", maxWidth: 480 }}>
          <h2>Create Location</h2>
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
            <input
              id="loc-tz"
              value={timezone}
              onChange={(e) => {
                setTimezone(e.target.value);
                setIdempotencyKey(crypto.randomUUID());
              }}
              onBlur={() => setTouched(true)}
            />
          </FormField>
          {formError && <p role="alert">{formError}</p>}
          <button type="submit" disabled={isCreating}>
            {isCreating ? "Creating..." : "Create Location"}
          </button>
        </form>
      )}
      <ViewState state={viewState} />
    </section>
  );
}
