import { useEffect, useId, useRef, useState } from "react";
import { roleLabels, reviewerRoles, type ReviewerRole } from "../features/auth/reviewerRoles";
import type { Role } from "../types/api";
import styles from "./AppShell.module.css";

type Props = {
  role: Role;
  onSelectRole?: (target: ReviewerRole) => void;
  onReviewerSignOut?: () => void;
};

export function ReviewerProfile({ role, onSelectRole, onReviewerSignOut }: Props) {
  const [open, setOpen] = useState(false);
  const wrap = useRef<HTMLDivElement>(null);
  const trigger = useRef<HTMLButtonElement>(null);
  const menuId = useId();

  useEffect(() => {
    if (!open) return;
    function dismiss(event: PointerEvent) {
      if (!wrap.current?.contains(event.target as Node)) setOpen(false);
    }
    document.addEventListener("pointerdown", dismiss);
    return () => document.removeEventListener("pointerdown", dismiss);
  }, [open]);

  function choose(action: () => void) {
    trigger.current?.focus();
    setOpen(false);
    action();
  }

  return (
    <div
      className={styles.profileWrap}
      ref={wrap}
      onBlur={(event) => {
        if (!event.currentTarget.contains(event.relatedTarget)) setOpen(false);
      }}
      onKeyDown={(event) => {
        if (open && event.key === "Escape") {
          event.stopPropagation();
          choose(() => undefined);
        }
      }}
    >
      <button
        ref={trigger}
        type="button"
        className={styles.profileBtn}
        aria-expanded={open}
        aria-controls={open ? menuId : undefined}
        onClick={() => setOpen((value) => !value)}
      >
        {roleLabels[role]} <span aria-hidden="true">▾</span>
      </button>
      {open && (
        <div id={menuId} className={styles.profileMenu} role="group" aria-label="Switch role">
          {reviewerRoles.map((target) => (
            <button
              key={target}
              type="button"
              className={`${styles.profileOption} ${role === target ? styles.profileOptionActive : ""}`}
              aria-current={role === target ? "true" : undefined}
              onClick={() => choose(() => onSelectRole?.(target))}
            >
              {roleLabels[target]} {role === target && <span aria-hidden="true">✓</span>}
            </button>
          ))}
          {role !== "guest" && (
            <button
              type="button"
              className={styles.profileOption}
              onClick={() => choose(() => onReviewerSignOut?.())}
            >
              Sign Out
            </button>
          )}
        </div>
      )}
    </div>
  );
}
