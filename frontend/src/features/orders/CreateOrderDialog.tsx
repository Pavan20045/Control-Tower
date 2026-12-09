import { useEffect, useState, type FormEvent } from "react";
import { Dialog } from "../../components/Dialog";
import { FormField } from "../../components/FormField";
import { useGetLocationsQuery, useGetSkusQuery } from "../catalog/catalogApi";
import { useCreateOrderMutation } from "./ordersApi";
import { useIdempotentKey } from "../../hooks/useIdempotentMutation";
import type { Priority } from "../../types/api";
import { parseApiError } from "../../utils/errors";
import styles from "./OrderForms.module.css";

const DRAFT_KEY = "ct_draft_order";

interface DraftState {
  order_number: string;
  customer_name: string;
  priority: Priority;
  requested_ship_date: string;
  preferred_location_id: string;
  lines: { sku_id: string; requested_qty: string; preferred_location_id: string }[];
}

const EMPTY_DRAFT: DraftState = {
  order_number: "",
  customer_name: "",
  priority: "MED",
  requested_ship_date: "",
  preferred_location_id: "",
  lines: [{ sku_id: "", requested_qty: "1", preferred_location_id: "" }],
};

export function CreateOrderDialog({ open, onClose }: { open: boolean; onClose: () => void }) {
  const { data: skus = [] } = useGetSkusQuery();
  const { data: locations = [] } = useGetLocationsQuery();
  const [createOrder, { isLoading }] = useCreateOrderMutation();
  const { getKey, renewKey } = useIdempotentKey();

  const [draft, setDraft] = useState<DraftState>(() => {
    const saved = sessionStorage.getItem(DRAFT_KEY);
    return saved ? (JSON.parse(saved) as DraftState) : EMPTY_DRAFT;
  });
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [serverError, setServerError] = useState<string | null>(null);

  useEffect(() => {
    sessionStorage.setItem(DRAFT_KEY, JSON.stringify(draft));
  }, [draft]);

  const validateField = (name: string, val: string): string => {
    if (name === "order_number" && !val.trim()) return "Enter an order number.";
    if (name === "customer_name" && !val.trim()) return "Enter a customer name.";
    return "";
  };

  const updateDraft = (patch: Partial<DraftState>) => {
    setDraft((prev) => ({ ...prev, ...patch }));
    renewKey();
  };

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setServerError(null);
    const nextErr: Record<string, string> = {};
    const oErr = validateField("order_number", draft.order_number);
    const cErr = validateField("customer_name", draft.customer_name);
    if (oErr) nextErr.order_number = oErr;
    if (cErr) nextErr.customer_name = cErr;
    if (draft.lines.some((l) => !l.sku_id || Number(l.requested_qty) <= 0)) {
      nextErr.lines = "Each line needs a SKU and quantity > 0.";
    }
    setErrors(nextErr);
    if (Object.keys(nextErr).length > 0) {
      const firstId = Object.keys(nextErr)[0];
      document.getElementById(`co-${firstId}`)?.focus();
      return;
    }

    try {
      await createOrder({
        idempotencyKey: getKey(),
        body: {
          order_number: draft.order_number.trim(),
          customer_name: draft.customer_name.trim(),
          priority: draft.priority,
          requested_ship_date: draft.requested_ship_date || null,
          preferred_location_id: draft.preferred_location_id
            ? Number(draft.preferred_location_id)
            : null,
          lines: draft.lines.map((l) => ({
            sku_id: Number(l.sku_id),
            requested_qty: Number(l.requested_qty),
            preferred_location_id: l.preferred_location_id ? Number(l.preferred_location_id) : null,
          })),
        },
      }).unwrap();
      renewKey();
      sessionStorage.removeItem(DRAFT_KEY);
      setDraft(EMPTY_DRAFT);
      onClose();
    } catch (err) {
      setServerError(parseApiError(err).message);
    }
  };

  return (
    <Dialog open={open} title="Create Order" onClose={onClose}>
      <form onSubmit={handleSubmit} className={styles.form} noValidate>
        {serverError && (
          <p className={styles.serverError} role="alert">
            {serverError}
          </p>
        )}
        <FormField id="co-order_number" label="Order Number" error={errors.order_number}>
          <input
            id="co-order_number"
            type="text"
            value={draft.order_number}
            onChange={(e) => {
              updateDraft({ order_number: e.target.value });
              if (errors.order_number) {
                setErrors((p) => ({
                  ...p,
                  order_number: validateField("order_number", e.target.value),
                }));
              }
            }}
            onBlur={(e) =>
              setErrors((p) => ({
                ...p,
                order_number: validateField("order_number", e.target.value),
              }))
            }
          />
        </FormField>
        <FormField id="co-customer_name" label="Customer Name" error={errors.customer_name}>
          <input
            id="co-customer_name"
            type="text"
            value={draft.customer_name}
            onChange={(e) => updateDraft({ customer_name: e.target.value })}
            onBlur={(e) =>
              setErrors((p) => ({
                ...p,
                customer_name: validateField("customer_name", e.target.value),
              }))
            }
          />
        </FormField>
        <div className={styles.row}>
          <FormField id="co-priority" label="Priority">
            <select
              id="co-priority"
              value={draft.priority}
              onChange={(e) => updateDraft({ priority: e.target.value as Priority })}
            >
              <option value="HIGH">HIGH</option>
              <option value="MED">MED</option>
              <option value="LOW">LOW</option>
            </select>
          </FormField>
          <FormField id="co-req-date" label="Requested Ship Date">
            <input
              id="co-req-date"
              type="date"
              value={draft.requested_ship_date}
              onChange={(e) => updateDraft({ requested_ship_date: e.target.value })}
            />
          </FormField>
        </div>
        <FormField id="co-pref-loc" label="Preferred Location">
          <select
            id="co-pref-loc"
            value={draft.preferred_location_id}
            onChange={(e) => updateDraft({ preferred_location_id: e.target.value })}
          >
            <option value="">Auto</option>
            {locations.map((loc) => (
              <option key={loc.id} value={loc.id}>
                {loc.code} — {loc.name}
              </option>
            ))}
          </select>
        </FormField>

        <fieldset className={styles.fieldset}>
          <legend>Order Lines</legend>
          {errors.lines && (
            <p className={styles.serverError} role="alert">
              {errors.lines}
            </p>
          )}
          {draft.lines.map((ln, idx) => (
            <div key={idx} className={styles.row}>
              <select
                aria-label={`Line ${idx + 1} SKU`}
                value={ln.sku_id}
                onChange={(e) => {
                  const next = [...draft.lines];
                  next[idx] = { ...ln, sku_id: e.target.value };
                  updateDraft({ lines: next });
                }}
              >
                <option value="">Select SKU</option>
                {skus.map((s) => (
                  <option key={s.id} value={s.id}>
                    {s.sku_code}
                  </option>
                ))}
              </select>
              <input
                aria-label={`Line ${idx + 1} Quantity`}
                type="number"
                min={1}
                value={ln.requested_qty}
                onChange={(e) => {
                  const next = [...draft.lines];
                  next[idx] = { ...ln, requested_qty: e.target.value };
                  updateDraft({ lines: next });
                }}
              />
            </div>
          ))}
          <button
            type="button"
            onClick={() =>
              updateDraft({
                lines: [
                  ...draft.lines,
                  { sku_id: "", requested_qty: "1", preferred_location_id: "" },
                ],
              })
            }
          >
            + Add Line
          </button>
        </fieldset>

        <div className={styles.actions}>
          <button type="button" onClick={onClose}>
            Cancel
          </button>
          <button type="submit" disabled={isLoading} className={styles.primaryBtn}>
            {isLoading ? "Creating..." : "Create Order"}
          </button>
        </div>
      </form>
    </Dialog>
  );
}
