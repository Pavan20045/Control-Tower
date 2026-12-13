import { createSlice, type PayloadAction } from "@reduxjs/toolkit";
import type { Role } from "../../types/api";

interface AuthState {
  role: Role;
}

const initialState: AuthState = {
  role: import.meta.env.DEV ? "planner" : "guest",
};

const authSlice = createSlice({
  name: "auth",
  initialState,
  reducers: {
    setRole(state, action: PayloadAction<Role>) {
      if (import.meta.env.DEV) state.role = action.payload;
    },
    setVerifiedRole(state, action: PayloadAction<Role>) {
      state.role = action.payload;
    },
  },
});

export const { setRole, setVerifiedRole } = authSlice.actions;
export const authReducer = authSlice.reducer;
export const selectRole = (state: { auth: AuthState }): Role => state.auth.role;
/** Capabilities are inherited without relabeling the authenticated actor. */
export const hasPlannerAccess = (role: Role): boolean =>
  role === "planner" || role === "supervisor";

export const selectIsPlanner = (state: { auth: AuthState }): boolean =>
  hasPlannerAccess(state.auth.role);

export const selectIsGuest = (state: { auth: AuthState }): boolean => state.auth.role === "guest";

export const selectIsSupervisor = (state: { auth: AuthState }): boolean =>
  state.auth.role === "supervisor";

export const selectCanUseAi = (state: { auth: AuthState }): boolean => state.auth.role !== "guest";
