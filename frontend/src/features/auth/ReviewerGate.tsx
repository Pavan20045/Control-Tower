import { Fragment, useState, type FormEvent, type ReactNode } from "react";
import { useDispatch } from "react-redux";
import { apiBaseUrl } from "../../app/apiConfig";
import { baseApi } from "../../app/baseApi";
import { Dialog } from "../../components/Dialog";
import { setVerifiedRole } from "./authSlice";
import { ReviewerAccess } from "./ReviewerAccess";
import { rememberReviewerCredential } from "./reviewerSession";
import styles from "./ReviewerGate.module.css";

type Props = {
  children: (onSignOut?: () => void, onSignIn?: () => void) => ReactNode;
};

export function ReviewerGate({ children }: Props) {
  const dispatch = useDispatch();
  const [signedIn, setSignedIn] = useState(false);
  const [prompt, setPrompt] = useState(false);
  const [pending, setPending] = useState(false);
  const [error, setError] = useState("");

  async function verify(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const credential = String(new FormData(form).get("credential") ?? "").trim();
    form.reset();
    if (!credential || pending) return;
    setPending(true);
    setError("");
    try {
      const response = await fetch(apiBaseUrl + "/me", {
        headers: { Authorization: "Bearer " + credential },
        cache: "no-store",
        credentials: "omit",
        redirect: "error",
      });
      if (response.status === 401) {
        setError("That reviewer credential was not accepted.");
        return;
      }
      if (!response.ok) throw new Error("Reviewer verification failed");
      const { role } = await response.json();
      if (role !== "support" && role !== "planner") throw new Error("Invalid reviewer role");
      rememberReviewerCredential(credential);
      dispatch(baseApi.util.resetApiState());
      dispatch(setVerifiedRole(role));
      setSignedIn(true);
      setPrompt(false);
    } catch {
      setError("Could not verify your access. Please try again.");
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

  function signOut() {
    rememberReviewerCredential(null);
    dispatch(setVerifiedRole("guest"));
    dispatch(baseApi.util.resetApiState());
    setSignedIn(false);
  }

  return (
    <ReviewerAccess.Provider value={openPrompt}>
      <Fragment key={signedIn ? "reviewer" : "guest"}>
        {children(signedIn ? signOut : undefined, signedIn ? undefined : openPrompt)}
      </Fragment>
      <Dialog open={prompt} title="Reviewer sign-in" onClose={closePrompt}>
        <div className={styles.card}>
          <p>Use your Planner or Support credential. You can browse the demo without signing in.</p>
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
