import { createContext, useContext, type ReactNode } from "react";
import type { ReviewerRole } from "./reviewerRoles";
import styles from "./ReviewerGate.module.css";

export const ReviewerAccess = createContext<(role?: ReviewerRole) => void>(() => undefined);
export function useReviewerSignIn() {
  const open = useContext(ReviewerAccess);
  return () => open();
}

export function SignInNotice({ children, role }: { children: ReactNode; role?: ReviewerRole }) {
  const signIn = useContext(ReviewerAccess);
  return (
    <div className={styles.accessNotice}>
      <p>{children}</p>
      <button type="button" onClick={() => signIn(role)}>
        Reviewer sign-in
      </button>
    </div>
  );
}
