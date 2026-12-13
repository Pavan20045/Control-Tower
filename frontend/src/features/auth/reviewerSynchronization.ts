import type { Role } from "../../types/api";
import { setVerifiedRole } from "./authSlice";
import { activeReviewerSession, markReviewerSession, reviewerEpoch } from "./reviewerSession";

export function syncReviewerRole(
  next: Role | undefined,
  current: Role,
  epoch: number,
  dispatch: (action: ReturnType<typeof setVerifiedRole>) => unknown,
) {
  if (next === undefined || epoch !== reviewerEpoch()) return;
  const signedIn = next !== "guest";
  if (next !== current || signedIn !== (activeReviewerSession() !== null)) {
    markReviewerSession(signedIn);
  }
  if (next !== current) dispatch(setVerifiedRole(next));
}
