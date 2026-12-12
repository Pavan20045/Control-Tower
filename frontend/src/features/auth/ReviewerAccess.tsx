import { createContext, useContext, type ReactNode } from "react";
import styles from "./ReviewerGate.module.css";

export const ReviewerAccess = createContext<() => void>(() => undefined);
export const useReviewerSignIn = () => useContext(ReviewerAccess);

export function SignInNotice({ children }: { children: ReactNode }) {
  const signIn = useReviewerSignIn();
  return (
    <div className={styles.accessNotice}>
      <p>{children}</p>
      <button type="button" onClick={signIn}>
        Reviewer sign-in
      </button>
    </div>
  );
}
