import type { ReactNode } from "react";
import styles from "./ViewState.module.css";

export type ViewStateKind =
  | { status: "loading"; label?: string }
  | { status: "empty"; title: string; description?: string }
  | { status: "error"; message: string; onRetry?: () => void }
  | { status: "ready"; children: ReactNode };

export function ViewState({ state }: { state: ViewStateKind }) {
  if (state.status === "loading") {
    return (
      <div className={styles.box} role="status" aria-live="polite">
        <p className={styles.muted}>{state.label ?? "Loading..."}</p>
      </div>
    );
  }
  if (state.status === "empty") {
    return (
      <div className={styles.box}>
        <p className={styles.title}>{state.title}</p>
        {state.description && <p className={styles.muted}>{state.description}</p>}
      </div>
    );
  }
  if (state.status === "error") {
    return (
      <div className={styles.errorBox} role="alert">
        <p className={styles.errorText}>{state.message}</p>
        {state.onRetry && (
          <button type="button" className={styles.retryBtn} onClick={state.onRetry}>
            Retry
          </button>
        )}
      </div>
    );
  }
  return <>{state.children}</>;
}
