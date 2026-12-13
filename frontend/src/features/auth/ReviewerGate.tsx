import { Fragment, useEffect, useRef, useState, type ReactNode } from "react";
import { useDispatch, useSelector } from "react-redux";
import type { Role } from "../../types/api";
import { selectRole, setVerifiedRole } from "./authSlice";
import { ReviewerAccess } from "./ReviewerAccess";
import { ReviewerPasswordDialog } from "./ReviewerPasswordDialog";
import type { ReviewerRole } from "./reviewerRoles";
import {
  clearLegacyReviewerCredential,
  endReviewerSession,
  markReviewerSession,
  ReviewerAttemptLimitError,
  restoreReviewerSession,
  startReviewerSession,
} from "./reviewerSession";

type Props = {
  onRoleChange: (role: Role) => void;
  children: (onSignOut: () => void, onSelectRole: (target: ReviewerRole) => void) => ReactNode;
};

export function ReviewerGate({ children, onRoleChange }: Props) {
  const dispatch = useDispatch();
  const role = useSelector(selectRole);
  const restoring = useRef<AbortController | null>(null);
  const [target, setTarget] = useState<ReviewerRole | "choose" | null>(null);
  const [pending, setPending] = useState(false);
  const [error, setError] = useState("");
  const [logoutError, setLogoutError] = useState("");

  useEffect(() => {
    clearLegacyReviewerCredential();
    const controller = new AbortController();
    restoring.current = controller;
    const timeout = window.setTimeout(() => controller.abort(), 75_000);
    void restoreReviewerSession(controller.signal)
      .then((verified) => {
        if (controller.signal.aborted || verified === "guest") return;
        markReviewerSession(true);
        dispatch(setVerifiedRole(verified));
      })
      .catch(() => {
        // Public demo access does not depend on restoring a session.
      });
    return () => {
      window.clearTimeout(timeout);
      controller.abort();
    };
  }, [dispatch]);

  function setSession(verified: Role) {
    markReviewerSession(verified !== "guest");
    dispatch(setVerifiedRole(verified));
    onRoleChange(verified);
  }

  async function verify(credential: string, nextRole: ReviewerRole) {
    setPending(true);
    setError("");
    try {
      const verified = await startReviewerSession(credential, nextRole);
      if (verified === "guest") {
        setError("That password was not accepted for this role.");
        return;
      }
      restoring.current?.abort();
      setSession(verified);
      setTarget(null);
    } catch (error) {
      setError(
        error instanceof ReviewerAttemptLimitError
          ? "Too many sign-in attempts. Wait a minute and try again."
          : "Could not verify the session. Try again and make sure cookies are enabled.",
      );
    } finally {
      setPending(false);
    }
  }

  function openPrompt(nextRole?: ReviewerRole) {
    if (nextRole === role || pending) return;
    setError("");
    setLogoutError("");
    setTarget(nextRole ?? "choose");
  }

  function closePrompt() {
    if (!pending) setTarget(null);
  }

  async function signOut() {
    if (pending || role === "guest") return;
    restoring.current?.abort();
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
      <Fragment key={role}>{children(() => void signOut(), openPrompt)}</Fragment>
      {target && (
        <ReviewerPasswordDialog
          role={target === "choose" ? undefined : target}
          pending={pending}
          error={error}
          onVerify={(credential, nextRole) => void verify(credential, nextRole)}
          onClose={closePrompt}
        />
      )}
    </ReviewerAccess.Provider>
  );
}
