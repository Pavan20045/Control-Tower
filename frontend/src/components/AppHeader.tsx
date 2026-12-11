import { useDispatch, useSelector } from "react-redux";
import { NavLink } from "react-router-dom";
import { selectRole, setRole } from "../features/auth/authSlice";
import type { Role } from "../types/api";
import styles from "./AppHeader.module.css";

export function AppHeader() {
  const role = useSelector(selectRole);
  const dispatch = useDispatch();

  return (
    <header className={styles.header}>
      <div className={styles.brand}>Control Tower</div>
      <nav className={styles.nav} aria-label="Main navigation">
        <NavLink to="/dashboard" className={styles.link}>
          Dashboard
        </NavLink>
        <NavLink to="/orders" className={styles.link}>
          Orders
        </NavLink>
        <NavLink to="/supply" className={styles.link}>
          Supply
        </NavLink>
        <NavLink to="/exceptions" className={styles.link}>
          Exceptions
        </NavLink>
        <NavLink to="/ai" className={styles.link}>
          AI
        </NavLink>
        <NavLink to="/skus" className={styles.link}>
          SKUs
        </NavLink>
        <NavLink to="/locations" className={styles.link}>
          Locations
        </NavLink>
        <NavLink to="/audit" className={styles.link}>
          Audit
        </NavLink>
      </nav>
      <div className={styles.roleWrap}>
        <label htmlFor="role-select" className={styles.roleLabel}>
          Role
        </label>
        <select
          id="role-select"
          value={role}
          onChange={(e) => dispatch(setRole(e.target.value as Role))}
        >
          <option value="planner">Planner (Full)</option>
          <option value="support">Support (Read-only)</option>
        </select>
      </div>
    </header>
  );
}
