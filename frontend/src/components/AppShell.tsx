import { readOrderReference } from "../features/orders/orderPaths";
import { useEffect, useState, type ReactNode } from "react";
import { useDispatch, useSelector } from "react-redux";
import { NavLink, useLocation } from "react-router-dom";
import { selectRole, setRole } from "../features/auth/authSlice";
import type { Role } from "../types/api";
import styles from "./AppShell.module.css";

const NAV_GROUPS = [
  {
    label: "WORKSPACE",
    items: [
      { to: "/dashboard", label: "Dashboard", icon: "◫" },
      { to: "/orders", label: "Orders", icon: "☰" },
      { to: "/supply", label: "Supply Management", icon: "⛟" },
      { to: "/procurement", label: "Procurement", icon: "⎙" },
      { to: "/exceptions", label: "Exceptions", icon: "⚠" },
    ],
  },
  {
    label: "INTELLIGENCE",
    items: [{ to: "/ai", label: "AI Planning Studio", icon: "✦" }],
  },
  {
    label: "MASTER DATA",
    items: [
      { to: "/skus", label: "SKUs", icon: "◰" },
      { to: "/locations", label: "Locations", icon: "⌖" },
    ],
  },
  {
    label: "GOVERNANCE",
    items: [{ to: "/audit", label: "Audit Logs", icon: "⏱" }],
  },
];

export function AppShell({
  children,
  onReviewerSignOut,
  onReviewerSignIn,
}: {
  children: ReactNode;
  onReviewerSignOut?: () => void;
  onReviewerSignIn?: () => void;
}) {
  const role = useSelector(selectRole);
  const dispatch = useDispatch();
  const location = useLocation();
  const [roleMenuOpen, setRoleMenuOpen] = useState(false);
  const [collapsed, setCollapsed] = useState(
    () => localStorage.getItem("ct_sidebar_collapsed") === "true",
  );
  const [mobileOpen, setMobileOpen] = useState(false);
  const [theme, setTheme] = useState<"dark" | "light">(() => {
    const saved = localStorage.getItem("ct_theme");
    return saved === "light" ? "light" : "dark";
  });

  useEffect(() => {
    document.documentElement.setAttribute("data-theme", theme);
    localStorage.setItem("ct_theme", theme);
  }, [theme]);

  return (
    <div className={styles.shell}>
      <aside
        aria-label="Sidebar navigation"
        className={`${styles.sidebar} ${collapsed ? styles.sidebarCollapsed : ""} ${
          mobileOpen ? styles.sidebarMobileOpen : ""
        }`}
      >
        <div className={styles.brandWrap}>
          <div style={{ display: "flex", alignItems: "center", gap: "0.6rem" }}>
            <div
              style={{
                width: 32,
                height: 32,
                borderRadius: 8,
                background: "#865D36",
                display: "flex",
                alignItems: "center",
                justifyContent: "center",
                flexShrink: 0,
                color: "#F5F1EC",
              }}
              aria-hidden="true"
            >
              <svg
                width="18"
                height="18"
                viewBox="0 0 24 24"
                fill="none"
                stroke="currentColor"
                strokeWidth="2"
              >
                <path d="M12 2L2 7l10 5 10-5-10-5z" />
                <path d="M2 17l10 5 10-5" />
                <path d="M2 12l10 5 10-5" />
              </svg>
            </div>
            {!collapsed && (
              <div>
                <div className={styles.brandTitle}>DeepFabric</div>
                <div className={styles.brandSub}>Supply Chain Intelligence</div>
              </div>
            )}
          </div>
          <button
            type="button"
            aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
            onClick={() =>
              setCollapsed((c) => {
                const next = !c;
                localStorage.setItem("ct_sidebar_collapsed", String(next));
                return next;
              })
            }
            style={{
              background: "transparent",
              border: "none",
              color: "#EADACB",
              cursor: "pointer",
              padding: "0.25rem",
              display: "flex",
              alignItems: "center",
            }}
          >
            <svg
              width="18"
              height="18"
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              strokeWidth="2"
            >
              <rect x="3" y="3" width="18" height="18" rx="2" />
              <path d="M9 3v18" />
              {collapsed ? <path d="M14 9l3 3-3 3" /> : <path d="M16 15l-3-3 3-3" />}
            </svg>
          </button>
        </div>

        {NAV_GROUPS.map((group) => (
          <nav key={group.label} className={styles.navGroup} aria-label={group.label}>
            {!collapsed && <div className={styles.groupLabel}>{group.label}</div>}
            {group.items.map((item) => (
              <NavLink
                key={item.to}
                to={item.to}
                title={collapsed ? item.label : undefined}
                onClick={() => setMobileOpen(false)}
                className={({ isActive }) =>
                  `${styles.navLink} ${isActive ? styles.navLinkActive : ""}`
                }
              >
                <span aria-hidden="true">{item.icon}</span>
                {!collapsed && <span>{item.label}</span>}
              </NavLink>
            ))}
          </nav>
        ))}
      </aside>

      <div className={styles.mainWrap}>
        <header className={styles.topbar}>
          <div className={styles.topbarLeft}>
            <button
              type="button"
              className={styles.mobileMenuBtn}
              aria-label="Toggle navigation menu"
              onClick={() => setMobileOpen((o) => !o)}
            >
              ☰ Menu
            </button>
            <nav className={styles.breadcrumb} aria-label="Breadcrumb">
              {(() => {
                const segs = location.pathname.split("/").filter(Boolean);
                const rootMap: Record<string, [string, string]> = {
                  dashboard: ["Workspace", "Dashboard"],
                  orders: ["Workspace", "Orders"],
                  supply: ["Workspace", "Supply Management"],
                  procurement: ["Workspace", "Procurement"],
                  exceptions: ["Workspace", "Exceptions"],
                  ai: ["Intelligence", "AI Planning Studio"],
                  skus: ["Master Data", "SKUs"],
                  locations: ["Master Data", "Locations"],
                  audit: ["Governance", "Audit Logs"],
                };
                const [group, page] = rootMap[segs[0] ?? "dashboard"] ?? ["Workspace", "Dashboard"];
                return (
                  <>
                    <span>{group}</span>
                    <span>›</span>
                    <span className={segs.length <= 1 ? styles.breadcrumbCurrent : undefined}>
                      {page}
                    </span>
                    {segs[1] && (
                      <>
                        <span>›</span>
                        <span className={styles.breadcrumbCurrent} aria-current="page">
                          {segs[0] === "orders"
                            ? (() => {
                                const ref = readOrderReference(location.pathname, location.search);
                                return typeof ref === "string" ? ref : "Order details";
                              })()
                            : "#" + segs[1]}
                        </span>
                      </>
                    )}
                  </>
                );
              })()}
            </nav>
          </div>
          <div className={styles.topbarRight}>
            <button
              type="button"
              className={styles.iconBtn}
              aria-label="Toggle theme"
              title={theme === "dark" ? "Switch to light mode" : "Switch to dark mode"}
              onClick={() => setTheme((t) => (t === "dark" ? "light" : "dark"))}
            >
              {theme === "dark" ? (
                <svg
                  width="16"
                  height="16"
                  viewBox="0 0 24 24"
                  fill="none"
                  stroke="currentColor"
                  strokeWidth="2"
                >
                  <circle cx="12" cy="12" r="5" />
                  <path d="M12 1v2M12 21v2M4.22 4.22l1.42 1.42M18.36 18.36l1.42 1.42M1 12h2M21 12h2M4.22 19.78l1.42-1.42M18.36 5.64l1.42-1.42" />
                </svg>
              ) : (
                <svg
                  width="16"
                  height="16"
                  viewBox="0 0 24 24"
                  fill="none"
                  stroke="currentColor"
                  strokeWidth="2"
                >
                  <path d="M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79z" />
                </svg>
              )}
            </button>
            {onReviewerSignIn ? (
              <div className={styles.profileWrap}>
                <span>Read-only demo</span>
                <button type="button" className={styles.profileBtn} onClick={onReviewerSignIn}>
                  Reviewer sign-in
                </button>
              </div>
            ) : onReviewerSignOut ? (
              <div className={styles.profileWrap}>
                <span>{role === "planner" ? "Planner" : "Support"}</span>{" "}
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
                    <div style={{ fontSize: "0.86rem", fontWeight: 600 }}>
                      {role === "planner" ? "Planner" : "Support"}
                    </div>
                    <div style={{ fontSize: "0.72rem", color: "var(--text-secondary)" }}>
                      {role === "planner" ? "Full access" : "Read-only"}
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
          </div>
        </header>
        <main className={styles.content}>{children}</main>
      </div>
    </div>
  );
}
