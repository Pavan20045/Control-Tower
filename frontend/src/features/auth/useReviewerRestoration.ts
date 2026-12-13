import { useEffect, useState } from "react";
import { useDispatch, useSelector, useStore } from "react-redux";
import type { Role } from "../../types/api";
import { selectRole } from "./authSlice";
import {
  clearLegacyReviewerCredential,
  restoreReviewerSession,
  reviewerEpoch,
} from "./reviewerSession";
import { syncReviewerRole } from "./reviewerSynchronization";

type RestoreStatus = "restoring" | "ready" | "unavailable";

export function useReviewerRestoration() {
  const dispatch = useDispatch();
  const role = useSelector(selectRole);
  const store = useStore<{ auth: { role: Role } }>();
  const [status, setStatus] = useState<RestoreStatus>(role === "guest" ? "restoring" : "ready");
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    if (status !== "restoring") return;
    clearLegacyReviewerCredential();
    const controller = new AbortController();
    const epoch = reviewerEpoch();
    const timeout = window.setTimeout(() => {
      controller.abort();
      setStatus("unavailable");
    }, 75_000);
    void restoreReviewerSession(controller.signal)
      .then((verified) => {
        if (controller.signal.aborted) return;
        syncReviewerRole(verified, store.getState().auth.role, epoch, dispatch);
        setStatus("ready");
      })
      .catch(() => {
        if (!controller.signal.aborted) setStatus("unavailable");
      })
      .finally(() => window.clearTimeout(timeout));
    return () => {
      controller.abort();
      window.clearTimeout(timeout);
    };
  }, [attempt, dispatch, status, store]);

  function retry() {
    setStatus("restoring");
    setAttempt((value) => value + 1);
  }

  return { status, retry, resolve: () => setStatus("ready") };
}
