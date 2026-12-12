import { useEffect, useState, type FormEvent, type ReactNode } from "react";
import { useDispatch } from "react-redux";
import { apiBaseUrl } from "../../app/apiConfig";
import { baseApi } from "../../app/baseApi";
import { setVerifiedRole } from "./authSlice";
import { rememberReviewerCredential, reviewerCredential } from "./reviewerSession";
import styles from "./ReviewerGate.module.css";

type Props = { children: (onSignOut?: () => void) => ReactNode };

export function ReviewerGate({ children }: Props) {
  const dispatch = useDispatch();
  const [signedIn, setSignedIn] = useState(false);
  const [checking, setChecking] = useState(() => !import.meta.env.DEV && Boolean(reviewerCredential()));
  const [pending, setPending] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    if (import.meta.env.DEV) return;
    const saved = reviewerCredential();
    if (!saved) {
      setChecking(false);
      return;
    }
    let cancelled = false;
    (async () => {
      try {
        const response = await fetch(apiBaseUrl + "/me", {
          headers: { Authorization: "Bearer " + saved },
          cache: "no-store",
          credentials: "omit",
          redirect: "error",
        });
        if (!response.ok) throw new Error("Session expired");
        const { role } = await response.json();
        if (role !== "support" && role !== "planner") throw new Error("Invalid role");
        if (!cancelled) {
          dispatch(setVerifiedRole(role));
          setSignedIn(true);
        }
      } catch {
        rememberReviewerCredential(null);
        if (!cancelled) {
          dispatch(baseApi.util.resetApiState());
          setSignedIn(false);
        }
      } finally {
        if (!cancelled) setChecking(false);
      }
    })();
    return () => {
      cancelled = true;
    };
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
    } catch {
      setError("Could not verify your access. Please try again.");
    } finally {
      setPending(false);
    }
  }

  if (import.meta.env.DEV) return children();
  if (checking) {
    return (
      <main className={styles.page}>
        <p>Verifying session...</p>
      </main>
    );
  }
  if (signedIn) {
    return children(() => {
      rememberReviewerCredential(null);
      setSignedIn(false);
      dispatch(baseApi.util.resetApiState());
    });
  }

  return (
    <main className={styles.page}>
      <section className={styles.card} aria-labelledby="reviewer-title">
        <div className={styles.brand}>DeepFabric</div>
        <h1 id="reviewer-title">Reviewer sign-in</h1>
        <p>Enter the credential you were given to open the control tower.</p>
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
        </form>
      </section>
    </main>
  );
}
