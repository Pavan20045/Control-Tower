const STORAGE_KEY = "df_reviewer_credential";
let activeCredential: string | null = null;

export function reviewerCredential(): string | null {
  if (activeCredential) return activeCredential;
  try {
    const stored = window.sessionStorage.getItem(STORAGE_KEY);
    if (stored) activeCredential = stored;
    return stored;
  } catch {
    return null;
  }
}

export function rememberReviewerCredential(credential: string | null): void {
  activeCredential = credential;
  try {
    if (credential) {
      window.sessionStorage.setItem(STORAGE_KEY, credential);
    } else {
      window.sessionStorage.removeItem(STORAGE_KEY);
    }
  } catch {
    // Ignore storage errors in restricted environments
  }
}
