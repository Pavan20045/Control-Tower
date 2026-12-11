let activeCredential: string | null = null;

export function reviewerCredential(): string | null {
  return activeCredential;
}

export function rememberReviewerCredential(credential: string | null): void {
  activeCredential = credential;
}
