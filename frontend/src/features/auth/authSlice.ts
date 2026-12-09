import { createSlice, type PayloadAction } from "@reduxjs/toolkit";
import type { Role } from "../../types/api";

interface AuthState {
  role: Role;
}

const initialState: AuthState = {
  role: "planner",
};

const authSlice = createSlice({
  name: "auth",
  initialState,
  reducers: {
    setRole(state, action: PayloadAction<Role>) {
      state.role = action.payload;
    },
  },
});

export const { setRole } = authSlice.actions;
export const authReducer = authSlice.reducer;
export const selectRole = (state: { auth: AuthState }): Role => state.auth.role;
export const selectIsPlanner = (state: { auth: AuthState }): boolean =>
  state.auth.role === "planner";
