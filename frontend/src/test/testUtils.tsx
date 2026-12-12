import type { ReactElement } from "react";
import { render } from "@testing-library/react";
import { Provider } from "react-redux";
import { MemoryRouter } from "react-router-dom";
import { configureStore } from "@reduxjs/toolkit";
import { baseApi } from "../app/baseApi";
import { authReducer } from "../features/auth/authSlice";
import type { Role } from "../types/api";

export function renderWithProviders(
  ui: ReactElement,
  { role = "planner", route = "/" }: { role?: Role; route?: string } = {},
) {
  const store = configureStore({
    reducer: {
      [baseApi.reducerPath]: baseApi.reducer,
      auth: authReducer,
    },
    preloadedState: {
      auth: { role, publicDemo: false },
    },
    middleware: (getDefault) => getDefault().concat(baseApi.middleware),
  });
  return {
    store,
    ...render(
      <Provider store={store}>
        <MemoryRouter initialEntries={[route]}>{ui}</MemoryRouter>
      </Provider>,
    ),
  };
}
