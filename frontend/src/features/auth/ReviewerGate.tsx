import { Fragment, useEffect, useRef, useState, type FormEvent, type ReactNode } from "react";
import { useDispatch, useSelector } from "react-redux";
import { baseApi } from "../../app/baseApi";
import { Dialog } from "../../components/Dialog";
import type { Role } from "../../types/api";
import { selectRole, setVerifiedRole } from "./authSlice";
import { ReviewerAccess } from "./ReviewerAccess";
import {
  clearLegacyReviewerCredential,
  endReviewerSession,
  markReviewerSession,
  restoreReviewerSession,
  startReviewerSession,
} from "./reviewerSession";
import styles from "./ReviewerGate.module.css";

type Props = {
  onVerifiedSignIn?: (role: Role) => void;
  children: (onSignOut?: () => void, onSignIn?: () => void) => ReactNode;
};

export function ReviewerGate({ children, onVerifiedSignIn }: Props) {
  const dispatch = useDispatch();
  const role = useSelector(selectRole);
  const signedIn = role !== "guest";
  const restoring = useRef<AbortController | null>(null);
  const [prompt, setPrompt] = useState(false);
  const [pending, setPending] = useState(false);
  const [error, setError] = useState("");
  const [logoutError, setLogoutError] = useState("");

  useEffect(() => {
    if (import.meta.env.DEV) return;
    clearLegacyReviewerCredential();
    const controller = new AbortController();
    restoring.current = controller;
    const timeout = window.setTimeout(() => controller.abort(), 75_000);
    void restoreReviewerSession(controller.signal)
      .then((verified) => {
        if (controller.signal.aborted || verified === "guest") return;
        markReviewerSession(true);
        dispatch(baseApi.util.resetApiState());
        dispatch(setVerifiedRole(verified));
        setPrompt(false);
      })
      .catch(() => {
        // Keep the public demo usable when the session is absent or the API is offline.
      });
    return () => {
      window.clearTimeout(timeout);
      controller.abort();
    };
  }, [dispatch]);

  function setSession(verified: Role) {
    markReviewerSession(verified !== "guest");
    dispatch(setVerifiedRole(verified));
    dispatch(baseApi.util.resetApiState());
  }

  async function verify(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const credential = String(new FormData(form).get("credential") ?? "").trim();
    form.reset();
    if (!credential || pending) return;
    restoring.current?.abort();
    setPending(true);
    setError("");
    try {
      const verified = await startReviewerSession(credential);
      if (verified === "guest") {
        setError("That reviewer credential was not accepted.");
        return;
      }
      setSession(verified);
      setPrompt(false);
      onVerifiedSignIn?.(verified);
    } catch {
      setError(
        "Could not verify your session. Please try again and make sure cookies are enabled.",
      );
    } finally {
      setPending(false);
    }
  }

  if (import.meta.env.DEV) return children();

  function openPrompt() {
    setError("");
    setPrompt(true);
  }

  function closePrompt() {
    if (!pending) setPrompt(false);
  }

  async function signOut() {
    if (pending) return;
    setPending(true);
    setLogoutError("");
    try {
      await endReviewerSession();
      setSession("guest");
    } catch {
      setLogoutError("Could not sign out. Check your connection and try again.");
    } finally {
      setPending(false);
    }
  }

  return (
    <ReviewerAccess.Provider value={openPrompt}>
      {logoutError && <p role="alert">{logoutError}</p>}
      <Fragment key={role}>
        {children(signedIn ? () => void signOut() : undefined, signedIn ? undefined : openPrompt)}
      </Fragment>
      <Dialog open={prompt} title="Reviewer sign-in" onClose={closePrompt}>
        <div className={styles.card}>
          <p>
            Use your Planner, Support, or Supervisor credential. You can browse the demo without
            signing in.
          </p>
          <form onSubmit={verify}>
            <label htmlFor="reviewer-credential">Reviewer credential</label>
            <input
              id="reviewer-credential"
              name="credential"
              type="password"
              autoComplete="off"
              maxLength={512}
              required
              disabled={pending}
            />
            {error && <p role="alert">{error}</p>}
            <button type="submit" disabled={pending}>
              {pending ? "Checking…" : "Sign in"}
            </button>
            <button type="button" onClick={closePrompt} disabled={pending}>
              Keep browsing
            </button>
          </form>
        </div>
      </Dialog>
    </ReviewerAccess.Provider>
  );
}
