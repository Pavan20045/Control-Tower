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
export const selectIsPlanner = (state: { auth: AuthState }): boolean =>
  state.auth.role === "planner";

export const selectIsGuest = (state: { auth: AuthState }): boolean => state.auth.role === "guest";

export const selectCanUseAi = (state: { auth: AuthState }): boolean => state.auth.role !== "guest";
