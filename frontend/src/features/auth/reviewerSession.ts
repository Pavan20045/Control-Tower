import { apiBaseUrl } from "../../app/apiConfig";
import type { ReviewerRole } from "./reviewerRoles";
import type { Role } from "../../types/api";

// No credential or session ID is stored in JavaScript. This counter distinguishes
// in-flight requests from earlier sign-ins; the cookie is managed by the browser.
let verifiedSession: number | null = null;
let generation = 0;

export function activeReviewerSession() {
  return verifiedSession;
}

export function markReviewerSession(signedIn: boolean) {
  generation += 1;
  verifiedSession = signedIn ? generation : null;
}

function requestOptions(signal?: AbortSignal): RequestInit {
  return { cache: "no-store", credentials: "include", redirect: "error", signal };
}

async function readRole(response: Response): Promise<Role> {
  if (response.status === 401) return "guest";
  if (!response.ok) throw new Error("Reviewer verification failed");
  const { role } = await response.json();
  if (role !== "support" && role !== "planner" && role !== "supervisor" && role !== "guest") {
    throw new Error("Invalid reviewer role");
  }
  return role;
}

export function clearLegacyReviewerCredential() {
  // Remove the previous release's plaintext credential without reading or reusing it.
  try {
    window.sessionStorage.removeItem("df_reviewer_credential");
  } catch {
    // Restricted browser storage does not prevent use of a secure session cookie.
  }
}

export async function restoreReviewerSession(signal?: AbortSignal) {
  return readRole(await fetch(apiBaseUrl + "/me", requestOptions(signal)));
}

export class ReviewerAttemptLimitError extends Error {}

export async function startReviewerSession(credential: string, target: ReviewerRole) {
  const response = await fetch(
    apiBaseUrl + "/reviewer-session?" + new URLSearchParams({ role: target }),
    {
      ...requestOptions(AbortSignal.timeout(75_000)),
      method: "POST",
      headers: { Authorization: "Bearer " + credential },
    },
  );
  if (response.status === 429) throw new ReviewerAttemptLimitError();
  const role = await readRole(response);
  if (role === "guest") return role;
  // A successful credential exchange is not enough: verify the browser kept the cookie.
  const verified = await restoreReviewerSession(AbortSignal.timeout(30_000));
  if (target !== role || role !== verified)
    throw new Error("Reviewer session cookie not available");
  return verified;
}

export async function endReviewerSession() {
  const response = await fetch(apiBaseUrl + "/reviewer-session", {
    ...requestOptions(AbortSignal.timeout(30_000)),
    method: "DELETE",
  });
  if (!response.ok) throw new Error("Could not sign out");
}

export function reviewerEpoch() {
  return generation;
}

let recheck: { epoch: number; result: Promise<Role | undefined> } | undefined;

export function recheckReviewerSession(epoch: number): Promise<Role | undefined> {
  if (epoch !== reviewerEpoch()) return Promise.resolve(undefined);
  if (recheck?.epoch === epoch) return recheck.result;
  const result = restoreReviewerSession(AbortSignal.timeout(20_000))
    .catch(() => undefined)
    .finally(() => {
      if (recheck?.result === result) recheck = undefined;
    });
  recheck = { epoch, result };
  return result;
}
