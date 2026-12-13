import { configureStore, createListenerMiddleware } from "@reduxjs/toolkit";
import { baseApi } from "./baseApi";
import { authReducer, setVerifiedRole } from "../features/auth/authSlice";

const roleChanges = createListenerMiddleware<{ auth: ReturnType<typeof authReducer> }>();
roleChanges.startListening({
  actionCreator: setVerifiedRole,
  effect: (_action, api) => {
    if (api.getOriginalState().auth.role !== api.getState().auth.role) {
      api.dispatch(baseApi.util.resetApiState());
    }
  },
});

export const store = configureStore({
  reducer: {
    auth: authReducer,
    [baseApi.reducerPath]: baseApi.reducer,
  },
  middleware: (getDefaultMiddleware) =>
    getDefaultMiddleware().prepend(roleChanges.middleware).concat(baseApi.middleware),
});

export type RootState = ReturnType<typeof store.getState>;
export type AppDispatch = typeof store.dispatch;
