import { useEffect, useRef } from "react";
import { useDispatch, useStore } from "react-redux";
import type { Role } from "../../types/api";
import { recheckReviewerSession, reviewerEpoch } from "./reviewerSession";
import { syncReviewerRole } from "./reviewerSynchronization";

const SESSION_SIGNAL = "reviewer-session-changed";

function openSessionChannel(): BroadcastChannel | null {
  try {
    return typeof BroadcastChannel === "undefined"
      ? null
      : new BroadcastChannel("deepfabric-reviewer");
  } catch {
    // A restricted browser can still revalidate on visibility changes.
    return null;
  }
}

export function useReviewerSessionSignals(enabled: boolean, busy: boolean) {
  const dispatch = useDispatch();
  const store = useStore<{ auth: { role: Role } }>();
  const channelRef = useRef<BroadcastChannel | null>(null);
  const busyRef = useRef(busy);
  busyRef.current = busy;

  useEffect(() => {
    if (!enabled) return;
    const channel = openSessionChannel();
    channelRef.current = channel;
    let active = true;
    let lastVisibleCheck = 0;
    function check() {
      if (busyRef.current) return;
      const epoch = reviewerEpoch();
      void recheckReviewerSession(epoch).then((role) => {
        if (active && !busyRef.current)
          syncReviewerRole(role, store.getState().auth.role, epoch, dispatch);
      });
    }
    function visible() {
      if (document.visibilityState !== "visible" || Date.now() - lastVisibleCheck < 5_000) return;
      lastVisibleCheck = Date.now();
      check();
    }
    function pageshow(event: PageTransitionEvent) {
      if (event.persisted) check();
    }
    function message(event: MessageEvent<unknown>) {
      if (event.data === SESSION_SIGNAL) check();
    }
    channel?.addEventListener("message", message);
    document.addEventListener("visibilitychange", visible);
    window.addEventListener("pageshow", pageshow);
    return () => {
      active = false;
      channel?.close();
      channelRef.current = null;
      document.removeEventListener("visibilitychange", visible);
      window.removeEventListener("pageshow", pageshow);
    };
  }, [dispatch, enabled, store]);

  return () => channelRef.current?.postMessage(SESSION_SIGNAL);
}
