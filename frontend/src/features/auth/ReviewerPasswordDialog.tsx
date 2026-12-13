import { useState, type FormEvent } from "react";
import { Dialog } from "../../components/Dialog";
import { reviewerRoles, roleLabels, type ReviewerRole } from "./reviewerRoles";
import styles from "./ReviewerGate.module.css";

type Props = {
  role?: ReviewerRole;
  pending: boolean;
  error: string;
  onClose: () => void;
  onVerify: (credential: string, role: ReviewerRole) => void;
};

export function ReviewerPasswordDialog({ role, pending, error, onClose, onVerify }: Props) {
  const [pickedRole, setPickedRole] = useState<ReviewerRole>("planner");
  const target = role ?? pickedRole;

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const credential = String(new FormData(form).get("credential") ?? "").trim();
    if (!credential || pending) return;
    form.reset();
    onVerify(credential, target);
  }

  return (
    <Dialog
      open
      title={role ? `Sign in as ${roleLabels[role]}` : "Reviewer sign-in"}
      onClose={onClose}
    >
      <form className={styles.passwordForm} onSubmit={submit}>
        {!role && (
          <label>
            Role
            <select
              value={pickedRole}
              onChange={(event) => {
                const next = reviewerRoles.find((choice) => choice === event.currentTarget.value);
                if (next) setPickedRole(next);
              }}
              disabled={pending}
            >
              {reviewerRoles.map((choice) => (
                <option key={choice} value={choice}>
                  {roleLabels[choice]}
                </option>
              ))}
            </select>
          </label>
        )}
        <label htmlFor="reviewer-credential">{roleLabels[target]} password</label>
        <input
          id="reviewer-credential"
          name="credential"
          type="password"
          autoComplete="current-password"
          aria-describedby={error ? "reviewer-password-error" : undefined}
          aria-invalid={Boolean(error)}
          maxLength={512}
          required
          disabled={pending}
        />
        {error && (
          <p role="alert" id="reviewer-password-error">
            {error}
          </p>
        )}
        <div className={styles.passwordActions}>
          <button type="button" onClick={onClose} disabled={pending}>
            Cancel
          </button>
          <button type="submit" disabled={pending}>
            {pending ? "Checking…" : "Sign in"}
          </button>
        </div>
      </form>
    </Dialog>
  );
}
