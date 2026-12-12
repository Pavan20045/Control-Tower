import { useEffect, useState, type FormEvent, type ReactNode } from "react";
import { useDispatch } from "react-redux";
import { apiBaseUrl } from "../../app/apiConfig";
import { baseApi } from "../../app/baseApi";
import { enablePublicDemo, setVerifiedRole } from "./authSlice";
import { rememberReviewerCredential } from "./reviewerSession";
import styles from "./ReviewerGate.module.css";

type Props = {
  children: (onSignOut?: () => void, onSignIn?: () => void) => ReactNode;
};

export function ReviewerGate({ children }: Props) {
  const dispatch = useDispatch();
  const [guestStatus, setGuestStatus] = useState<"checking" | "available" | "unavailable">(
    import.meta.env.DEV ? "unavailable" : "checking",
  );
  const [signedIn, setSignedIn] = useState(false);
  const [prompt, setPrompt] = useState(false);
  const [pending, setPending] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    if (import.meta.env.DEV) return;
    const controller = new AbortController();
    async function checkGuestAccess() {
      try {
        const response = await fetch(apiBaseUrl + "/me", {
          cache: "no-store",
          credentials: "omit",
          redirect: "error",
          signal: controller.signal,
        });
        const available = response.ok && (await response.json()).role === "guest";
        if (controller.signal.aborted) return;
        if (available) {
          dispatch(enablePublicDemo());
          dispatch(setVerifiedRole("guest"));
        }
        setGuestStatus(available ? "available" : "unavailable");
      } catch {
        if (!controller.signal.aborted) setGuestStatus("unavailable");
      }
    }
    void checkGuestAccess();
    return () => controller.abort();
  }, [dispatch]);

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
      dispatch(baseApi.util.resetApiState());
      rememberReviewerCredential(credential);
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
  if (guestStatus === "checking") {
    return (
      <main className={styles.page} aria-busy="true">
        <p>Opening DeepFabric…</p>
      </main>
    );
  }
  if (signedIn) {
    return children(() => {
      rememberReviewerCredential(null);
      dispatch(baseApi.util.resetApiState());
      if (guestStatus === "available") dispatch(setVerifiedRole("guest"));
      setSignedIn(false);
    });
  }
  if (guestStatus === "available" && !prompt) return children(undefined, () => setPrompt(true));

  return (
    <main className={styles.page}>
      <section className={styles.card} aria-labelledby="reviewer-title">
        <div className={styles.brand}>DeepFabric</div>
        <h1 id="reviewer-title">Reviewer sign-in</h1>
        <p>Enter your reviewer credential to unlock authorized controls.</p>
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
          {guestStatus === "available" && (
            <button
              type="button"
              disabled={pending}
              onClick={() => {
                setError("");
                setPrompt(false);
              }}
            >
              Back to demo
            </button>
          )}
        </form>
      </section>
    </main>
  );
}
