import { useState } from "react";
import { useDispatch } from "react-redux";
import { hasPlannerAccess, setRole } from "../features/auth/authSlice";
import type { Role } from "../types/api";
import styles from "./AppShell.module.css";

type Props = {
  role: Role;
  onReviewerSignIn?: () => void;
  onReviewerSignOut?: () => void;
};

export function ReviewerProfile({ role, onReviewerSignIn, onReviewerSignOut }: Props) {
  const dispatch = useDispatch();
  const [roleMenuOpen, setRoleMenuOpen] = useState(false);
  const roleLabel = {
    planner: "Planner",
    support: "Support",
    supervisor: "Supervisor",
    guest: "Guest",
  }[role];
  return (
    <>
      {onReviewerSignIn ? (
        <div className={styles.profileWrap}>
          <span>Read-only demo</span>
          <button type="button" className={styles.profileBtn} onClick={onReviewerSignIn}>
            Reviewer sign-in
          </button>
        </div>
      ) : onReviewerSignOut ? (
        <div className={styles.profileWrap}>
          <span>{roleLabel}</span>{" "}
          <button type="button" className={styles.profileBtn} onClick={onReviewerSignOut}>
            Sign out
          </button>
        </div>
      ) : (
        <div className={styles.profileWrap}>
          <button
            type="button"
            className={styles.profileBtn}
            aria-label="Role switcher"
            aria-expanded={roleMenuOpen}
            onClick={() => setRoleMenuOpen((o) => !o)}
          >
            <span className={styles.avatar}>{role === "planner" ? "P" : "S"}</span>
            <span>
              <div style={{ fontSize: "0.86rem", fontWeight: 600 }}>{roleLabel}</div>
              <div style={{ fontSize: "0.72rem", color: "var(--text-secondary)" }}>
                {hasPlannerAccess(role) ? "Full access" : "Read-only"}
              </div>
            </span>
            <span style={{ fontSize: "0.75rem", color: "var(--text-secondary)" }}>▾</span>
          </button>
          {roleMenuOpen && (
            <div className={styles.profileMenu}>
              <div className={styles.profileMenuLabel}>SWITCH ROLE</div>
              {(
                [
                  ["planner", "Planner", "Full operational access"],
                  ["support", "Support", "Restricted operational access"],
                ] as [Role, string, string][]
              ).map(([val, label, desc]) => (
                <button
                  key={val}
                  type="button"
                  className={`${styles.profileOption} ${
                    role === val ? styles.profileOptionActive : ""
                  }`}
                  onClick={() => {
                    dispatch(setRole(val));
                    setRoleMenuOpen(false);
                  }}
                >
                  <span>
                    <div style={{ fontWeight: 600, fontSize: "0.86rem" }}>{label}</div>
                    <div style={{ fontSize: "0.75rem", color: "var(--text-secondary)" }}>
                      {desc}
                    </div>
                  </span>
                  {role === val && <span>✓</span>}
                </button>
              ))}
            </div>
          )}
        </div>
      )}
    </>
  );
}
